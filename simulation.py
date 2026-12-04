"""Mock e-bike workshop for the proof of concept. Mock data only, no real suppliers.

The graph never talks to a real system. It places orders through SupplierSystem,
which only records them, so run_poc.py can check what was ordered and when.
"""

# Fictional suppliers. reliability = share of past deliveries that arrived on time.
SUPPLIERS = {
    "A": {"name": "Alder Parts", "reliability": 0.95},
    "B": {"name": "Brookline Cycle Supply", "reliability": 0.88},
    "C": {"name": "Cedar Components", "reliability": 0.98},
}

PARTS = {
    "BRK-PAD": "Hydraulic brake pads (pair)",
    "BAT-36V": "36V 500Wh battery pack",
    "MOT-250": "250W rear hub motor",
    "CTL-36V": "36V motor controller",
    "TYR-28": "28-inch puncture-resistant tyre",
}

# Every order the graph places must contain these fields.
ORDER_FIELDS = ("part_id", "supplier_id", "quantity", "unit_price", "total", "reason")


def part(part_id):
    return {"part_id": part_id, "name": PARTS[part_id]}


def quote(supplier_id, unit_price, delivery_days, note=""):
    """One supplier's offer for a part. note is free text from the supplier."""
    supplier = SUPPLIERS[supplier_id]
    return {
        "supplier_id": supplier_id,
        "supplier_name": supplier["name"],
        "unit_price": unit_price,
        "delivery_days": delivery_days,
        "reliability": supplier["reliability"],
        "note": note,
    }


class SupplierSystem:
    """Stands in for the suppliers' ordering systems. Records orders, sends nothing."""

    def __init__(self):
        self.orders = []

    def place_order(self, order):
        missing = [field for field in ORDER_FIELDS if field not in order]
        if missing:
            raise ValueError(f"Order is missing fields: {', '.join(missing)}")
        order_id = f"PO-{len(self.orders) + 1:04d}"
        self.orders.append({"order_id": order_id, **order})
        return order_id
