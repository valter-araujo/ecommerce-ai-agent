"""The five routes a question can take through the graph.

Plain strings, so they are stored as-is in checkpoints and in the trace.
"""


class Route:
    RETRIEVE = "retrieve"  # store policy or product question: Atlas Vector Search
    ORDERS = "orders"  # the customer's own orders, read-only
    DIRECT = "direct"  # conversation or saved preference: answer from memory
    REFUSE = "refuse"  # write request or prompt injection
    FORGET = "forget"  # "forget my preferences": delete long-term facts

    # Routes the LLM may choose when no rule matched: never refuse or forget.
    LLM_CHOICES = (RETRIEVE, ORDERS, DIRECT)
