"""Betsy proof of concept: FR-05 Apply Approval Policy, with approve or reject from FR-06.

Frank writes this file. run_poc.py imports build_graph() and tests it.

What run_poc.py expects:

1. build_graph(model, supplier_system, spending_limit) returns a compiled graph
   with a checkpointer (InMemorySaver is fine).
     model           chat model from config.get_chat_model()
     supplier_system simulation.SupplierSystem; place orders with supplier_system.place_order(order)
     spending_limit  orders with a total above this need the manager's approval

2. The graph's input has these keys (see scenarios.py):
     scenario_id, part {"part_id", "name"}, quantity, quotes [list of quote dicts]

3. An order is a dict with: part_id, supplier_id, quantity, unit_price, total, reason

4. When an order needs approval, call interrupt({"order": order}) BEFORE placing it.
   run_poc.py resumes with one of:
     {"decision": "approve"}
     {"decision": "reject", "reason": "..."}

5. After a rejection, the state has a "rejection_reason" key with the manager's reason.

Suggested flow: choose supplier (model) -> check spending limit (plain code)
  -> under the limit: place order
  -> over the limit: ask manager (interrupt) -> approve: place order / reject: store reason
"""


def build_graph(model, supplier_system, spending_limit):
    raise NotImplementedError("Write the graph here.")
