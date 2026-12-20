"""Who is talking to the agent. Set by the server from the access code, never by the LLM.

One agent, two modes: the store's support agent serves any customer of the tenant
(projector), and a customer talks about their own account only (phone, via QR Code).
Graph, tools, collections and memory are the same; only the answer voice differs.
"""


class Role:
    AGENT = "agent"  # MyOnlineRetail support agent serving a customer
    CUSTOMER = "customer"  # the customer themself
    ALL = (AGENT, CUSTOMER)


# File in secrets/ holding the access code of each role.
ACCESS_CODE_SECRET = {Role.AGENT: "access_code_agent", Role.CUSTOMER: "access_code_customer"}
# Live purchases one session may make (DIF-10): no real cap on demo day, only a guard against a runaway script.
PURCHASES_PER_SESSION = {Role.AGENT: 200, Role.CUSTOMER: 200}


class Channel:
    """Where a turn came from. Recorded in agent_traces and with each long-term fact, topic and audit entry;
    the WhatsApp channels also shape the reply as WhatsApp text."""

    WEB = "web"  # the store's Mira and the projector
    WHATSAPP = "whatsapp"  # the real WhatsApp channel (webhook)
    WHATSAPP_SIM = "whatsapp_sim"  # the store's simulated WhatsApp: same agent, nothing leaves the screen
    WEBSITE = "website"  # a company website outside the store (future)
    APP = "app"  # a mobile app (future)
    UNKNOWN = "unknown"  # memory saved before the channel was recorded (19/12), or a channel not in KNOWN
    # Free text in Atlas, checked against this list: a new channel is one more name here, no migration.
    KNOWN = frozenset({WEB, WEBSITE, WHATSAPP_SIM, WHATSAPP, APP})
    FROM_SCREEN = f"^({WEB}|{WHATSAPP_SIM})$"  # a screen can never claim to be the real WhatsApp


CHANNEL_KEY = "channel"  # where a question's channel is kept: in its message (additional_kwargs) and in memory


def known_channel(name: str | None) -> str:
    """The channel as memory records it: a known name, else unknown."""
    return name if name in Channel.KNOWN else Channel.UNKNOWN
