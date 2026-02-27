import scrapy


class ProductItem(scrapy.Item):
    """
    Représentation d'un produit dans le format requis.
    Les noms de champs correspondent exactement au schéma de sortie attendu.
    """

    timestamp = scrapy.Field()
    RPC = scrapy.Field()
    url = scrapy.Field()
    title = scrapy.Field()
    marketing_tags = scrapy.Field()
    brand = scrapy.Field()
    section = scrapy.Field()
    price_data = scrapy.Field()
    stock = scrapy.Field()
    assets = scrapy.Field()
    metadata = scrapy.Field()
    variants = scrapy.Field()

