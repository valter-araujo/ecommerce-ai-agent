"""Make the generated catalog read like a store: unique names, coherent materials, real descriptions.

The generator draws each product's name and attributes at random (an «Ember Wool Beanie» made of
leather, two products with the same name). This step runs right after make_products and before the
orders, so order lines carry the final names. It draws nothing at random: every other generated value
stays the same. Descriptions say what the product is for, so the store's semantic search
($vectorSearch) has meaning to find, and each product also gets its name and description in pt-BR
and es (keys "pt" and "es") for the language analyzers of the text search ($search).
"""

from dataclasses import dataclass

LOCALES = ("pt", "es")  # keys of products[].locales (Atlas Search paths), not screen locales


@dataclass(frozen=True)
class Noun:
    """What a product type is made of and what it is for, in the three store languages."""

    image: str  # drawing on the store screen (frontend/src/store/art.tsx)
    material: str
    use: dict[str, str]  # locale -> one sentence on what it is for ("en" plus LOCALES)
    name: dict[str, str]  # locale -> the noun in that language (pt-BR and es)
    waterproof: bool | None = None  # outerwear only
    extra: tuple[tuple[str, str], ...] = ()  # other attributes fixed by the noun (sole, fit)


NOUNS = {
    "Rain Jacket": Noun(
        "rain-jacket",
        "recycled nylon",
        {
            "en": "A light rain jacket with sealed seams and a hood, for wet commutes and city rain.",
            "pt": "Jaqueta leve para chuva, com costuras seladas e capuz, para dias de chuva na cidade.",
            "es": "Chaqueta ligera para la lluvia, con costuras selladas y capucha, para días de lluvia en la ciudad.",
        },
        {"pt": "Jaqueta de Chuva", "es": "Chaqueta de Lluvia"},
        waterproof=True,
    ),
    "Parka": Noun(
        "parka",
        "recycled nylon",
        {
            "en": "A long waterproof parka with a warm lining, for cold and rainy winter days.",
            "pt": "Parka longa e impermeável com forro quente, para dias frios e chuvosos de inverno.",
            "es": "Parka larga e impermeable con forro cálido, para días fríos y lluviosos de invierno.",
        },
        {"pt": "Parka", "es": "Parka"},
        waterproof=True,
    ),
    "Wool Coat": Noun(
        "wool-coat",
        "wool blend",
        {
            "en": "A tailored wool coat for cold, dry days at the office or out in the evening.",
            "pt": "Casaco de lã de corte reto para dias frios e secos, no escritório ou à noite.",
            "es": "Abrigo de lana de corte recto para días fríos y secos, en la oficina o por la noche.",
        },
        {"pt": "Casaco de Lã", "es": "Abrigo de Lana"},
        waterproof=False,
    ),
    "Puffer Jacket": Noun(
        "puffer",
        "recycled nylon",
        {
            "en": "A light quilted puffer jacket that packs small and keeps you warm when it gets cold.",
            "pt": "Jaqueta puffer leve e acolchoada, que dobra pequena e aquece quando esfria.",
            "es": "Chaqueta acolchada ligera, que se pliega pequeña y abriga cuando hace frío.",
        },
        {"pt": "Jaqueta Puffer", "es": "Chaqueta Acolchada"},
        waterproof=True,
    ),
    "Trail Runner": Noun(
        "runner",
        "mesh",
        {
            "en": "A light, breathable running shoe with grip for trails, parks and daily runs.",
            "pt": "Tênis de corrida leve e respirável, com tração para trilhas, parques e corridas diárias.",
            "es": "Zapatilla de correr ligera y transpirable, con agarre para senderos, parques y carreras diarias.",
        },
        {"pt": "Tênis de Trilha", "es": "Zapatilla de Trail"},
        extra=(("sole", "rubber"),),
    ),
    "Leather Boot": Noun(
        "boot",
        "leather",
        {
            "en": "A sturdy leather ankle boot for cold weather and long days on foot.",
            "pt": "Bota de couro resistente, de cano curto, para o frio e dias longos de caminhada.",
            "es": "Bota de cuero resistente, de caña baja, para el frío y días largos a pie.",
        },
        {"pt": "Bota de Couro", "es": "Bota de Cuero"},
        extra=(("sole", "rubber"),),
    ),
    "Canvas Sneaker": Noun(
        "sneaker",
        "canvas",
        {
            "en": "An everyday canvas sneaker, light and easy to wear with jeans or shorts.",
            "pt": "Tênis de lona para o dia a dia, leve e fácil de usar com jeans ou bermuda.",
            "es": "Zapatilla de lona para el día a día, ligera y fácil de llevar con vaqueros o bermudas.",
        },
        {"pt": "Tênis de Lona", "es": "Zapatilla de Lona"},
        extra=(("sole", "EVA foam"),),
    ),
    "Merino Sweater": Noun(
        "sweater",
        "merino",
        {
            "en": "A soft merino wool sweater, warm without bulk, for cool days and layering.",
            "pt": "Suéter macio de lã merino, quente sem volume, para dias frescos e sobreposição.",
            "es": "Suéter suave de lana merino, abriga sin volumen, para días frescos y capas.",
        },
        {"pt": "Suéter Merino", "es": "Suéter Merino"},
        extra=(("fit", "regular"),),
    ),
    "Linen Shirt": Noun(
        "shirt",
        "linen",
        {
            "en": "A breathable linen shirt for hot summer days and beach evenings.",
            "pt": "Camisa de linho respirável para dias quentes de verão e noites na praia.",
            "es": "Camisa de lino transpirable para días calurosos de verano y noches en la playa.",
        },
        {"pt": "Camisa de Linho", "es": "Camisa de Lino"},
        extra=(("fit", "relaxed"),),
    ),
    "Cotton Tee": Noun(
        "tee",
        "organic cotton",
        {
            "en": "A basic organic cotton t-shirt for every day and for working out.",
            "pt": "Camiseta básica de algodão orgânico para o dia a dia e para treinar.",
            "es": "Camiseta básica de algodón orgánico para el día a día y para entrenar.",
        },
        {"pt": "Camiseta de Algodão", "es": "Camiseta de Algodón"},
        extra=(("fit", "regular"),),
    ),
    "Chino Trousers": Noun(
        "trousers",
        "twill",
        {
            "en": "Smart chino trousers in cotton twill, for the office and the weekend.",
            "pt": "Calça chino de sarja de algodão, para o escritório e o fim de semana.",
            "es": "Pantalón chino de sarga de algodón, para la oficina y el fin de semana.",
        },
        {"pt": "Calça Chino", "es": "Pantalón Chino"},
        extra=(("fit", "slim"),),
    ),
    "Denim Jeans": Noun(
        "jeans",
        "denim",
        {
            "en": "Classic straight denim jeans that go with everything, every day.",
            "pt": "Calça jeans reta clássica, que combina com tudo, todos os dias.",
            "es": "Vaqueros rectos clásicos que combinan con todo, todos los días.",
        },
        {"pt": "Calça Jeans", "es": "Vaqueros"},
        extra=(("fit", "straight"),),
    ),
    "Cargo Shorts": Noun(
        "shorts",
        "ripstop",
        {
            "en": "Tough ripstop cargo shorts with pockets, for hiking and hot days outdoors.",
            "pt": "Bermuda cargo de ripstop resistente, com bolsos, para trilhas e dias quentes ao ar livre.",
            "es": "Bermudas cargo de ripstop resistente, con bolsillos, para senderismo y días de calor al aire libre.",
        },
        {"pt": "Bermuda Cargo", "es": "Bermuda Cargo"},
        extra=(("fit", "relaxed"),),
    ),
    "Wool Beanie": Noun(
        "beanie",
        "wool",
        {
            "en": "A warm knitted wool beanie for cold mornings and winter trips.",
            "pt": "Gorro de lã tricotado e quente para manhãs frias e viagens de inverno.",
            "es": "Gorro de lana tejido y cálido para mañanas frías y viajes de invierno.",
        },
        {"pt": "Gorro de Lã", "es": "Gorro de Lana"},
    ),
    "Leather Belt": Noun(
        "belt",
        "leather",
        {
            "en": "A full-grain leather belt with a metal buckle, for jeans and chinos.",
            "pt": "Cinto de couro legítimo com fivela de metal, para jeans e calças chino.",
            "es": "Cinturón de cuero genuino con hebilla de metal, para vaqueros y chinos.",
        },
        {"pt": "Cinto de Couro", "es": "Cinturón de Cuero"},
    ),
    "Canvas Tote": Noun(
        "tote",
        "canvas",
        {
            "en": "A roomy canvas tote bag for the beach, the market or the laptop.",
            "pt": "Bolsa sacola de lona espaçosa para a praia, a feira ou o notebook.",
            "es": "Bolso tote de lona amplio para la playa, el mercado o el portátil.",
        },
        {"pt": "Bolsa de Lona", "es": "Bolso de Lona"},
    ),
}


def split_name(name: str, adjectives: list[str]) -> tuple[str, str]:
    """«Cedar Rain Jacket» -> («Cedar», «Rain Jacket»)."""
    adjective, noun = name.split(" ", 1)
    if adjective not in adjectives or noun not in NOUNS:
        raise ValueError(f"unexpected product name: {name}")
    return adjective, noun


def unique_adjective(adjective: str, noun: str, adjectives: list[str], taken: set[str]) -> str:
    """The drawn adjective if free, else the next free one in the list (deterministic)."""
    start = adjectives.index(adjective)
    for step in range(len(adjectives)):
        candidate = adjectives[(start + step) % len(adjectives)]
        if f"{candidate} {noun}" not in taken:
            return candidate
    raise ValueError(f"no free name left for {noun}")


def polish_product(product: dict, adjective: str, noun: str) -> None:
    spec = NOUNS[noun]
    name = f"{adjective} {noun}"
    product["name"] = name
    product["image"] = spec.image
    product["description"] = f"{name}: {spec.use['en']}"
    attributes = {"material": spec.material, **dict(spec.extra)}
    if spec.waterproof is not None:
        attributes["waterproof"] = spec.waterproof
    product["attributes"] = attributes
    product["locales"] = {
        locale: {"name": f"{spec.name[locale]} {adjective}", "description": spec.use[locale]} for locale in LOCALES
    }


def polish_catalog(products: list[dict], adjectives: list[str]) -> None:
    """Give every product a unique name, the material of its noun and a description, in place.

    Products keep their order, _id, category, variants and regions. A product whose drawn name is
    already taken moves to the next free adjective; the first one keeps its name.
    """
    taken: set[str] = set()
    for product in products:
        adjective, noun = split_name(product["name"], adjectives)
        adjective = unique_adjective(adjective, noun, adjectives, taken)
        taken.add(f"{adjective} {noun}")
        polish_product(product, adjective, noun)


def add_ratings(products: list[dict], reviews: list[dict]) -> None:
    """products[].rating = {average, count} from the reviews (the cards show ★ 4.4 (37))."""
    by_product: dict[str, list[int]] = {}
    for review in reviews:
        by_product.setdefault(review["productId"], []).append(review["rating"])
    for product in products:
        ratings = by_product.get(product["_id"], [])
        product["rating"] = {
            "average": round(sum(ratings) / len(ratings), 1) if ratings else None,
            "count": len(ratings),
        }
