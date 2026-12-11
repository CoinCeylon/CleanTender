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
  SetWinner { vendor: VerificationKeyHash }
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
    let buyer_signed = list.has(self.extra_signatories, d.buyer)
    let auditor_signed = list.has(self.extra_signatories, d.auditor)

    when redeemer is {
      Cancel -> and {
          buyer_signed,
          d.vendor == None,
        }

      SetWinner { vendor } -> {
        expect [cont] =
          list.filter(self.outputs, fn(o) { o.address == own_addr })
        expect InlineDatum(raw) = cont.datum
        expect new_d: Datum = raw
        and {
          buyer_signed,
          d.vendor == None,
          new_d == Datum { ..d, vendor: Some(vendor) },
          lovelace_of(cont.value) >= own_value,
        }
      }

      Release -> {
        expect Some(vendor) = d.vendor
        expect Some(amount) = list.at(d.milestones, d.paid)
        let is_last = d.paid + 1 == list.length(d.milestones)
        let continues =
          if is_last {
            True
          } else {
            expect [cont] =
              list.filter(self.outputs, fn(o) { o.address == own_addr })
            expect InlineDatum(raw) = cont.datum
            expect new_d: Datum = raw
            and {
              new_d == Datum { ..d, paid: d.paid + 1 },
              lovelace_of(cont.value) >= own_value - amount,
            }
          }
        and {
          buyer_signed,
          auditor_signed,
          paid_to(self.outputs, vendor) >= amount,
          continues,
        }
      }
    }
  }
}