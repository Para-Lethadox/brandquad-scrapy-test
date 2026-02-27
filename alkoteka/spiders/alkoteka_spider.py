import json
import re
import time
from typing import Dict, List, Optional
from urllib.parse import urlencode, urlparse

import scrapy
from scrapy.http import Response
from scrapy.utils.project import get_project_settings

from alkoteka.items import ProductItem


class AlkotekaSpider(scrapy.Spider):
    name = "alkoteka"
    allowed_domains = ["alkoteka.com"]

    START_URLS: List[str] = [
        "https://alkoteka.com/catalog/slaboalkogolnye-napitki-2",
        # Ajoutez ici au moins deux autres catégories avec >= 100 produits chacune.
    ]

    custom_settings = {
        "FEED_EXPORT_ENCODING": "utf-8",
    }

    def __init__(self, categories_file: Optional[str] = None, city_uuid: Optional[str] = None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.categories_file = categories_file

        settings = get_project_settings()
        self.region_cookie_name = settings.get("REGION_COOKIE_NAME")
        self.region_cookie_value = settings.get("REGION_COOKIE_VALUE")

        # UUID de ville pour les requêtes API (région).
        # Peut être passé en argument du spider: -a city_uuid=...
        # ou laissé à une valeur par défaut.
        self.city_uuid = city_uuid or settings.get(
            "ALKOTEKA_CITY_UUID",
            # Valeur par défaut (exemple public trouvé dans les requêtes du site).
            "396df2b5-7b2b-11eb-80cd-00155d039009",
        )

    def start_requests(self):
        urls = self._get_category_urls()

        cookies: Dict[str, str] = {}
        if self.region_cookie_name and self.region_cookie_value:
            cookies[self.region_cookie_name] = self.region_cookie_value
            self.logger.info(
                "Utilisation du cookie de région %s=%s",
                self.region_cookie_name,
                self.region_cookie_value,
            )

        for url in urls:
            yield scrapy.Request(
                url=url,
                callback=self.parse_category,
                cookies=cookies or None,
                dont_filter=True,
            )

    def _get_category_urls(self) -> List[str]:
        if self.categories_file:
            try:
                urls: List[str] = []
                with open(self.categories_file, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#"):
                            continue
                        if line.startswith("http://") or line.startswith("https://"):
                            urls.append(line)
                if urls:
                    self.logger.info(
                        "Catégories chargées depuis le fichier %s (%d url)",
                        self.categories_file,
                        len(urls),
                    )
                    return urls
            except OSError as exc:
                self.logger.warning(
                    "Impossible de lire le fichier de catégories %s: %s",
                    self.categories_file,
                    exc,
                )

        self.logger.info(
            "Utilisation des catégories par défaut START_URLS (%d url)",
            len(self.START_URLS),
        )
        return list(self.START_URLS)

    def parse_category(self, response: Response):
        """
        Pour chaque page de catégorie HTML, on dérive le slug de la catégorie racine
        et on interroge directement l'API JSON /web-api/v1/product.
        """
        root_slug = self._extract_root_category_slug(response.url)
        page = 1
        api_url = self._build_api_url(root_slug=root_slug, page=page)

        self.logger.info(
            "Chargement des produits via API pour la catégorie '%s' (page %d)",
            root_slug,
            page,
        )

        yield scrapy.Request(
            api_url,
            callback=self.parse_api,
            cb_kwargs={"root_slug": root_slug, "page": page},
            dont_filter=True,
        )

    def _extract_root_category_slug(self, url: str) -> str:
        """
        Extrait le slug de catégorie racine à partir de l'URL de catégorie.
        Exemple:
            https://alkoteka.com/catalog/slaboalkogolnye-napitki-2 -> slaboalkogolnye-napitki-2
        """
        path = urlparse(url).path.strip("/")
        parts = [p for p in path.split("/") if p]
        if not parts:
            return ""
        # On prend le dernier segment après /catalog/
        return parts[-1]

    def _build_api_url(self, root_slug: str, page: int) -> str:
        """
        Construit l'URL de l'API produit pour une catégorie donnée.
        Exemple:
        https://alkoteka.com/web-api/v1/product?city_uuid=...&page=1&per_page=50&root_category_slug=slaboalkogolnye-napitki-2
        """
        base = "https://alkoteka.com/web-api/v1/product"
        params = {
            "city_uuid": self.city_uuid,
            "page": page,
            "per_page": 50,
            "root_category_slug": root_slug,
        }
        return f"{base}?{urlencode(params)}"

    def parse_api(self, response: Response, root_slug: str, page: int):
        """
        Parse la réponse JSON de l'API produit pour une catégorie.
        Gère également la pagination.
        """
        try:
            data = json.loads(response.text)
        except json.JSONDecodeError:
            self.logger.error("Réponse JSON invalide pour %s", response.url)
            return

        results = data.get("results", []) or []
        meta = data.get("meta", {}) or {}

        self.logger.info(
            "API catégorie '%s': page %d, %d produits",
            root_slug,
            meta.get("current_page", page),
            len(results),
        )

        for product in results:
            partial_item = self._item_from_api_product(product)
            slug = product.get("slug") or ""
            if slug:
                detail_url = (
                    f"https://alkoteka.com/web-api/v1/product/{slug}"
                    f"?city_uuid={self.city_uuid}"
                )
                yield scrapy.Request(
                    detail_url,
                    callback=self._enrich_from_detail,
                    cb_kwargs={"partial_item": partial_item},
                    dont_filter=True,
                )
            else:
                yield partial_item

        has_more = meta.get("has_more_pages")
        current_page = int(meta.get("current_page", page))
        if has_more:
            next_page = current_page + 1
            next_url = self._build_api_url(root_slug=root_slug, page=next_page)
            yield scrapy.Request(
                next_url,
                callback=self.parse_api,
                cb_kwargs={"root_slug": root_slug, "page": next_page},
                dont_filter=True,
            )

    def _item_from_api_product(self, product: Dict) -> ProductItem:
        """
        Construit un ProductItem à partir d'un dict de produit renvoyé par l'API /web-api/v1/product.
        """
        item = ProductItem()

        item["timestamp"] = int(time.time())

        url = product.get("product_url") or ""
        item["url"] = url

        vendor_code = product.get("vendor_code")
        uuid = product.get("uuid")
        slug = product.get("slug")
        rpc = None
        if vendor_code is not None:
            rpc = str(vendor_code)
        elif uuid:
            rpc = uuid
        elif slug:
            rpc = slug
        else:
            rpc = url.rstrip("/").split("/")[-1] if url else ""
        item["RPC"] = rpc

        name = (product.get("name") or "").strip()
        filter_labels = product.get("filter_labels") or []
        variant_parts: List[str] = []
        for label in filter_labels:
            flt = (label.get("filter") or "").lower()
            title = (label.get("title") or "").strip()
            if flt in {"obem", "cvet", "ves"} and title and title not in name:
                variant_parts.append(title)
        if variant_parts:
            title = f"{name}, {', '.join(variant_parts)}"
        else:
            title = name
        item["title"] = title

        action_labels = product.get("action_labels") or []
        marketing_tags = []
        for al in action_labels:
            t = (al.get("title") or "").strip()
            if t:
                marketing_tags.append(t)
        item["marketing_tags"] = marketing_tags

        # Le brand sera enrichi via l'API détail dans _enrich_from_detail.
        item["brand"] = ""

        section: List[str] = []
        category = product.get("category") or {}
        parent = category.get("parent") or {}
        parent_name = (parent.get("name") or "").strip()
        category_name = (category.get("name") or "").strip()
        if parent_name:
            section.append(parent_name)
        if category_name:
            section.append(category_name)
        item["section"] = section

        price = product.get("offline_price") or product.get("price") or 0
        prev_price = product.get("prev_price")
        current_price = float(price)
        if prev_price is None:
            original_price = current_price
        else:
            original_price = float(prev_price)

        sale_tag = ""
        if original_price and current_price and original_price > current_price:
            discount = round((original_price - current_price) / original_price * 100)
            sale_tag = f"Скидка {discount}%"

        item["price_data"] = {
            "current": current_price,
            "original": original_price,
            "sale_tag": sale_tag,
        }

        available = bool(product.get("available"))
        quantity_total = product.get("quantity_total")
        count = int(quantity_total) if isinstance(quantity_total, (int, float)) else 0
        item["stock"] = {
            "in_stock": available,
            "count": count,
        }

        image_url = product.get("image_url") or ""
        item["assets"] = {
            "main_image": image_url,
            "set_images": [image_url] if image_url else [],
            "view360": [],
            "video": [],
        }

        metadata: Dict[str, str] = {}
        metadata["__description"] = ""

        if vendor_code is not None:
            metadata["vendor_code"] = str(vendor_code)
        if uuid:
            metadata["uuid"] = uuid
        if slug:
            metadata["slug"] = slug

        subname = product.get("subname")
        if subname:
            metadata["subname"] = str(subname)

        status = product.get("status")
        if status:
            metadata["status"] = str(status)

        if category_name:
            metadata["category"] = category_name
        if parent_name:
            metadata["category_parent"] = parent_name

        category_slug = (category.get("slug") or "").strip()
        if category_slug:
            metadata["category_slug"] = category_slug
        parent_slug = (parent.get("slug") or "").strip()
        if parent_slug:
            metadata["category_parent_slug"] = parent_slug

        if image_url:
            metadata["image_url"] = image_url

        item["metadata"] = metadata

        # Nombre de variantes détectées via les filter_labels (volume, couleur, poids).
        has_variant_attr = any(
            (lbl.get("filter") or "").lower() in {"obem", "cvet", "ves"}
            for lbl in filter_labels
        )
        item["variants"] = len(filter_labels) if has_variant_attr else 1

        return item

    def _enrich_from_detail(self, response: Response, partial_item: ProductItem):
        """
        Enrichit un item partiel (issu de l'API liste) avec les données de l'API détail :
        brand, description, et variantes complètes.

        L'API détail est : GET /web-api/v1/product/{slug}?city_uuid=...
        Elle retourne un objet unique (pas une liste).
        """
        try:
            data = json.loads(response.text)
        except json.JSONDecodeError:
            self.logger.error("Réponse JSON invalide (détail) pour %s", response.url)
            yield partial_item
            return

        # L'API détail peut retourner l'objet directement ou dans une clé "result"
        product = data.get("result") or data.get("product") or data

        # --- Brand ---
        brand = (
            product.get("brand")
            or product.get("producer")
            or product.get("manufacturer")
            or ""
        )
        if isinstance(brand, dict):
            brand = brand.get("name") or brand.get("title") or ""
        partial_item["brand"] = str(brand).strip()

        # --- Description ---
        description = (
            product.get("description")
            or product.get("full_description")
            or product.get("body")
            or ""
        )
        metadata = partial_item.get("metadata") or {}
        metadata["__description"] = str(description).strip()
        partial_item["metadata"] = metadata

        # --- Variantes ---
        # Chercher une clé "variants", "modifications", "offers", etc.
        raw_variants = (
            product.get("variants")
            or product.get("modifications")
            or product.get("offers")
            or []
        )
        if isinstance(raw_variants, list) and len(raw_variants) > 1:
            partial_item["variants"] = len(raw_variants)
        # Sinon on garde la valeur déjà calculée dans _item_from_api_product

        yield partial_item

