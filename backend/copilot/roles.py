"""Who is talking to the agent. Set by the server from the access code, never by the LLM.

One agent, two modes: the store's support agent serves any customer of the tenant
(projector), and a customer talks about their own account only (phone, via QR Code).
Graph, tools, collections and memory are the same; only the answer voice differs.
"""


class Role:
    AGENT = "agent"  # MyOnlineRetail support agent serving a customer
    CUSTOMER = "customer"  # the customer themself
    ALL = (AGENT, CUSTOMER)


# Messages one session may send, and per minute: protects the LLM budget during the demo.
MESSAGES_PER_SESSION = {Role.AGENT: 200, Role.CUSTOMER: 20}
MESSAGES_PER_MINUTE = {Role.AGENT: 20, Role.CUSTOMER: 6}
# File in secrets/ holding the access code of each role.
ACCESS_CODE_SECRET = {Role.AGENT: "access_code_agent", Role.CUSTOMER: "access_code_customer"}
# Live purchases one session may make (DIF-10): no real cap on demo day, only a guard against a runaway script.
PURCHASES_PER_SESSION = {Role.AGENT: 200, Role.CUSTOMER: 200}
# Voice recordings turned into text (DIF-08): each one costs OpenAI time, sending is counted apart.
TRANSCRIPTIONS_PER_SESSION = {Role.AGENT: 100, Role.CUSTOMER: 10}
TRANSCRIPTIONS_PER_MINUTE = {Role.AGENT: 10, Role.CUSTOMER: 4}
