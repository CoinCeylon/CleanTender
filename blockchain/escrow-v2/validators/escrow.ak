use aiken/collection/list
use aiken/crypto.{VerificationKeyHash}
use cardano/address.{VerificationKey}
use cardano/assets.{lovelace_of}
use cardano/transaction.{
  InlineDatum, Output, OutputReference, Transaction, find_input,
}

pub type Datum {
  buyer: VerificationKeyHash,
  auditor: VerificationKeyHash,
  vendor: Option<VerificationKeyHash>,
  milestones: List<Int>,
  paid: Int,
}

pub type Action {
  SetWinner { vendor: VerificationKeyHash, winning_bid: Int }
  Release
  Cancel
}

fn paid_to(outputs: List<Output>, vk: VerificationKeyHash) -> Int {
  list.foldl(
    outputs,
    0,
    fn(o, acc) {
      when o.address.payment_credential is {
        VerificationKey(h) ->
          if h == vk {
            acc + lovelace_of(o.value)
          } else {
            acc
          }
        _ -> acc
      }
    },
  )
}

// Proportional amounts, rounding down except the final milestone which receives the remainder.
fn scaled(plan: List<Int>, budget: Int, bid: Int, remaining: Int) -> List<Int> {
  when plan is {
    [] -> []
    [_] -> [remaining]
    [first, ..rest] -> {
      let amount = first * bid / budget
      [amount, ..scaled(rest, budget, bid, remaining - amount)]
    }
  }
}

validator escrow {
  spend(
    datum: Option<Datum>,
    redeemer: Action,
    own_ref: OutputReference,
    self: Transaction,
  ) {
    expect Some(d) = datum
    expect Some(own_input) = find_input(self.inputs, own_ref)
    let own_addr = own_input.output.address
    let own_value = lovelace_of(own_input.output.value)
    expect [_] = list.filter(self.inputs, fn(i) { i.output.address == own_addr })
    let buyer_signed = list.has(self.extra_signatories, d.buyer)
    let auditor_signed = list.has(self.extra_signatories, d.auditor)

    when redeemer is {
      Cancel -> and {
          buyer_signed,
          d.vendor == None,
          paid_to(self.outputs, d.buyer) >= own_value,
        }

      SetWinner { vendor, winning_bid } -> {
        expect d.buyer != d.auditor
        expect list.all(d.milestones, fn(amount) { amount >= 1000000 })
        let budget = list.foldl(d.milestones, 0, fn(amount, acc) { amount + acc })
        expect budget > 0
        expect winning_bid > 0 && winning_bid <= budget
        let plan = scaled(d.milestones, budget, winning_bid, winning_bid)
        expect [cont] =
          list.filter(self.outputs, fn(o) { o.address == own_addr })
        expect InlineDatum(raw) = cont.datum
        expect new_d: Datum = raw
        and {
          buyer_signed,
          d.vendor == None,
          d.paid == 0,
          list.all(plan, fn(amount) { amount >= 1000000 }),
          new_d == Datum { ..d, vendor: Some(vendor), milestones: plan },
          own_value >= budget + 2000000,
          lovelace_of(cont.value) == own_value,
        }
      }

      Release -> {
        expect Some(vendor) = d.vendor
        expect Some(amount) = list.at(d.milestones, d.paid)
        let is_last = d.paid + 1 == list.length(d.milestones)
        let continues =
          if is_last {
            let refund = if vendor == d.buyer { own_value } else { own_value - amount }
            and {
              list.length(list.filter(self.outputs, fn(o) { o.address == own_addr })) == 0,
              paid_to(self.outputs, d.buyer) >= refund,
            }
          } else {
            expect [cont] =
              list.filter(self.outputs, fn(o) { o.address == own_addr })
            expect InlineDatum(raw) = cont.datum
            expect new_d: Datum = raw
            and {
              new_d == Datum { ..d, paid: d.paid + 1 },
              lovelace_of(cont.value) == own_value - amount,
            }
          }
        and {
          buyer_signed,
          auditor_signed,
          d.buyer != d.auditor,
          amount >= 1000000,
          paid_to(self.outputs, vendor) >= amount,
          continues,
        }
      }
    }
  }
}

test proportional_settlement() {
  scaled([2000000, 3000000, 5000000], 10000000, 7000000, 7000000) == [1400000, 2100000, 3500000]
}

test last_milestone_gets_rounding_remainder() {
  scaled([2000000, 3000000, 5000000], 10000000, 7000001, 7000001) == [1400000, 2100000, 3500001]
}
