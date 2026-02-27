from itemadapter import ItemAdapter


class AlkotekaPipeline:
    """
    Pipeline d'exemple.
    Pour ce test on s'appuie principalement sur la sortie Scrapy (-O result.json),
    donc aucun traitement particulier n'est appliqué ici.
    """

    def process_item(self, item, spider):
        _ = ItemAdapter(item)
        return item

