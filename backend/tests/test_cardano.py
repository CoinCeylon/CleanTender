import pytest

from app.services import cardano


BUYER = bytes(range(28))
AUDITOR = bytes(range(28, 56))
VENDOR = bytes(range(60, 88))
def datum_hex(paid: int, vendor: bytes | None = None) -> str:
    vendor_part = "d8799f581c" + vendor.hex() + "ff" if vendor else "d87a80"
    return (
        "d8799f581c"
        + BUYER.hex()
        + "581c"
        + AUDITOR.hex()
        + vendor_part
        + "9f1903e81907d0ff"
        + f"{paid:02x}"
        + "ff"
    )


def test_decode_escrow_datum_without_vendor():
    assert cardano.decode_datum(datum_hex(0)) == cardano.EscrowDatum(False, [1000, 2000], 0)


def test_decode_escrow_datum_with_vendor_and_paid_count():
    assert cardano.decode_datum(datum_hex(1, VENDOR)) == cardano.EscrowDatum(True, [1000, 2000], 1)


@pytest.mark.parametrize("datum", ["d879", "05", datum_hex(0) + "00"])
def test_invalid_escrow_datum_is_reported_as_cardano_error(datum):
    with pytest.raises(cardano.CardanoError):
        cardano.decode_datum(datum)


def test_escrow_history_reads_each_transaction_once(monkeypatch):
    address = "addr_test1wescrow"
    lock_tx, award_tx, release_tx, final_tx = (byte * 64 for byte in "abcd")

    def escrow_output(paid, consumed_by, vendor=None):
        return {
            "address": address,
            "inline_datum": datum_hex(paid, vendor),
            "output_index": 0,
            "consumed_by_tx": consumed_by,
        }

    def spending(previous, outputs):
        return {"inputs": [{"tx_hash": previous, "output_index": 0}], "outputs": outputs}

    transactions = {
        lock_tx: {"outputs": [escrow_output(0, award_tx)]},
        award_tx: spending(lock_tx, [escrow_output(0, release_tx, VENDOR)]),
        release_tx: spending(award_tx, [escrow_output(1, final_tx, VENDOR)]),
        final_tx: spending(release_tx, []),
    }
    calls = []

    def fetch(path):
        tx = path.split("/")[2]
        calls.append(tx)
        return transactions[tx]

    monkeypatch.setattr(cardano, "_get", fetch)
    assert cardano.escrow_state(lock_tx, award_tx) == cardano.EscrowState(
        [(0, release_tx), (1, final_tx)], paid=2, finished=True,
    )
    assert calls == [lock_tx, award_tx, release_tx, final_tx]
