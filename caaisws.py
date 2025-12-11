"""
modul: caaisws
-----------------
Tento modul slouží k volání editačních webových složeb CAAIS.

Autor: ⓒ 2025 Richard Chudoba, Digitální a informační agentura
Licence: European Union Public Licence (EUPL v1.2) – https://eupl.eu/1.2/cs/
"""

from dataclasses import dataclass
from lxml import etree
import requests
import argparse
import os
import logging

WS10 = "WS10" # konstanta pro verzi 1.0 webových složeb
WS11 = "WS11" # konstanta pro verzi 1.1 webových složeb

XMLNS = { # jmenné prostory jednotlivých verzí
    WS10: "http://userportal.novell.com/ws/WS-LA-1.0",
    WS11: "http://userportal.novell.com/ws/WS-LA-1.1",
}

USER_LIST_PAGE_SIZE = 500 # stránkování záznamů, například v GetUserListResponse
DEFAULT_LOGGER_NAME = "caaisws"

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S%z",
    force=True
)

logger = logging.getLogger(DEFAULT_LOGGER_NAME)

class Config:
    """
    Globální stav konfigurace, který se nastaví voláním parse_args().
    """

    args = None
    dry_run = False
    ws_version: str|None = None
    credentials: dict|None = None

    @classmethod
    def parse_args(cls, parser: argparse.ArgumentParser) -> None:
        """
        Na základě argumentů příkazové řádků nastaví konfiguraci.

        :param parser: argument parser
        """
        args = parser.parse_args()
        if args.dry_run:
            cls.dry_run = True
            cls.ws_version = WS11
            cls.credentials = {"cert": (None, None), "auth": (None, None)}
        elif args.cert and args.key:
            cls.ws_version = WS11
            cls.credentials = {"cert": (args.cert, args.key), "auth": (None, None)}
        elif args.user and (args.password or os.getenv("CAAIS_PASSWORD")):
            cls.ws_version = WS10
            cls.credentials = {"cert": (None, None), "auth": (args.user, args.password or os.getenv("CAAIS_PASSWORD"))}
        else:
            parser.error("Musíte zadat buď --cert a --key, nebo --user a --password.")

        cls.args = args

    @classmethod
    def setup_log(cls, logger = logger):
        """
        Upraví nastavení loggeru podle argumentů příkazového řádku.

        :param logger: logger
        """
        logger.setLevel(logging.DEBUG if cls.args.debug else logging.INFO)
        if cls.args.logfile:
            file_handler = logging.FileHandler(cls.args.logfile, encoding="utf-8")
            # file_handler.setLevel(level)
            file_handler.setFormatter(logging.getLogger().handlers[0].formatter)
            logger.addHandler(file_handler)

    @classmethod
    def is_WS10(cls) -> bool:
        return cls.ws_version == WS10

    @classmethod
    def is_WS11(cls) -> bool:
        return cls.ws_version == WS11


def add_common_args(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """
    Přidá společné argumenty do parseru příkazové řádky.

        :param parser: argument parser
    :return: argument parser
    """
    parser.add_argument("--env", help="Prostředí a rozhraní CAAIS pro volání editační webové služby",
                        choices=["caais.gov.cz", "caais.cms2.cz", "caais-test-ext.gov.cz", "caais-test-ext.cms2.cz", "caais-edu.gov.cz", "caais-edu.cms2.cz"], required=True)
    parser.add_argument("--org", help="Zkratka organizace v CAAIS (napříkad DIACZ)", required=True)
    auth_ws11 = parser.add_argument_group("Autentizace při použití webových služeb verze 1.1")
    auth_ws11.add_argument("--cert", help="Cesta k PEM souboru s X.509 certifikátem", required=False)
    auth_ws11.add_argument("--key", help="Cesta k PEM souboru s privátnímu klíčem náležícímu certifikátu", required=False)
    auth_ws10 = parser.add_argument_group("Autentizace při použití webových služeb verze 1.0")
    auth_ws10.add_argument("-u", "--user", help="Uživatelské jméno lokálního administrátora")
    auth_ws10.add_argument("-p", "--password", help="Heslo lokálního administrátora")
    parser.add_argument("-n", "--dry-run", help="Nevolá webovou službu, pouze vypíše XML requests", action="store_true")
    parser.add_argument("-d", "--debug", help="Zapne debug úroveň logování", action="store_true")
    parser.add_argument("--logfile", help="Cesta k soubor pro zapsání logu", required=False)
    return parser


def endpoint(ws_family = 1):
    """
    Vrátí endpoint webových služeb dle globálního nastavení. Pro webové služby verze 1.1 je nutné uvést jejich rodinu.
    Pro kontrukci endpointu se používá aktivní konfigurace.

    :param ws_family: rodina webových služeb 1.1: 1, 2, 3
    :return: URL endpointu
    """
    if Config.ws_version == WS11:
        endpoint = f'https://cert-externaleditapi11.{Config.args.env}/spravadat/ws-edit/{ws_family}/call/{Config.args.org}'
    elif Config.ws_version == WS10:
        endpoint = f'https://externaleditapi10.{Config.args.env}/spravadat/ws/call/{Config.args.org}'
    else:
        raise ValueError("Neznámá verze webové služby")
    return endpoint


def xmlns(ws_version: str|None = None) -> str:
    """
    Vrátí XML jmenný prostor dané verze editačních webových služeb.
    Pokud není zadána jako parametr, je načtena z aktivní konfigurace.

    :param ws_version:
    :return:
    """
    return XMLNS[ws_version or Config.ws_version]


def _namespace_of_root_element(root, tagname: str, prefix: str = "ws") -> dict:
    """
    Vrátí XML jmenný prostor kořenového elementu. Současně ověří, že jméno tagu kořenového elementu odpovídá
    očekávanému.

    :param root: XML
    :param tagname: očekávané jméno tagu kořenového elementu
    :param prefix: požadovaný prefix jmenného prostoru
    :return: dict {prefix: xmlns}
    """
    qname = etree.QName(root)
    if qname.namespace in XMLNS.values() and qname.localname == tagname:
        return {prefix: qname.namespace}
    else:
        raise ValueError("Neočekávaný kořenový element: " + str(qname))


# Definice datové třídy
@dataclass
class CaaisUser:
    jmeno: str
    prijmeni: str
    email: str
    mobil: str | None = None
    telefon: str | None = None
    tituly_pred: str | None = None
    tituly_za: str | None = None
    cert_ca: str | None = None
    cert_sn: str | None = None
    cislo_op: str | None = None
    username: str | None = None
    active: bool = True

    def log_str(self) -> str:
        """
        Formátuje data uživatele pro potřeby záznamu v logu

        :return:
        """
        return f"{self.jmeno} {self.prijmeni} ({self.username or '<empty>'}; {self.email})"


def parse_get_user_list_response(xml_response: str) -> tuple[int, list[str]]:
    """

    :param xml_response:
    :return: celkový počet profilů, seznam jmen profilů
    """
    try:
        root = etree.fromstring(xml_response.encode("utf-8"))
        ns = _namespace_of_root_element(root, "GetUserListResponse")
        total = int(root.get("total"))
        object_ids = root.xpath("./ws:row/@object-id", namespaces = ns)
        return total, object_ids
    except etree.ParseError as e:
        raise ValueError(f"Chyba při parsování XML: {e}")


def parse_get_user_response(xml_response: str) -> CaaisUser:
    """

    :param xml_response:
    :return:
    """
    try:
        root = etree.fromstring(xml_response.encode("utf-8"))
        ns = _namespace_of_root_element(root, "GetUserResponse")
        return CaaisUser(
            jmeno=root.findtext('./ws:firstname', namespaces = ns),
            prijmeni=root.findtext('./ws:surname', namespaces = ns),
            email=root.findtext('./ws:email/ws:item/ws:email', namespaces = ns),
            mobil=root.findtext('./ws:telephoneNumber/ws:item[ws:type="1"]/ws:number', namespaces = ns),
            telefon=root.findtext('./ws:telephoneNumber/ws:item[ws:type="2"]/ws:number', namespaces = ns),
            tituly_pred=root.findtext('./ws:titulPred', namespaces = ns),
            tituly_za=root.findtext('./ws:titulZa', namespaces = ns),
            cert_ca=root.findtext('./ws:clientCertificate/ws:item[1]/ws:issuer', namespaces = ns),
            cert_sn=root.findtext('./ws:clientCertificate/ws:item[1]/ws:number', namespaces = ns),
            active=(root.findtext('./ws:loginDisabled', namespaces=ns).upper() == "FALSE"),
        )

    except etree.ParseError as e:
        raise ValueError(f"Chyba při parsování XML: {e}")


def parse_create_user_response(xml_response: str) -> str:
    try:
        root = etree.fromstring(xml_response.encode("utf-8"))
        _namespace_of_root_element(root, "CreateUserResponse")
        return root.attrib.get("object-id")
    except etree.ParseError as e:
        raise ValueError(f"Chyba při parsování XML: {e}")


def parse_response(xml_response: str, expected_root_tagname: str) -> None:
    try:
        root = etree.fromstring(xml_response.encode("utf-8"))
        ns = _namespace_of_root_element(root, expected_root_tagname)
        status = root.findtext("./status", ns)
        if status != "200":
            raise ValueError(f"{root.tagname} status: {status}")
        else:
            raise ValueError("Neočekávaná odpověď: " + xml_response)
    except etree.ParseError as e:
        raise ValueError(f"Chyba při parsování XML: {e}")


def build_get_user_list_request(start: int|str, _xmlns: str|None = None) -> str:
    root = etree.Element(
        "GetUserListRequest",
        nsmap={None: _xmlns or xmlns()},
        attrib={
            "start": str(start),
        }
    )
    return etree.tostring(root, encoding="unicode", pretty_print=True)

def build_get_user_request(username: str, _xmlns: str|None = None) -> str:
    root = etree.Element(
        "GetUserRequest",
        nsmap={None: _xmlns or xmlns()},
        attrib={
            "object-id": username,
        }
    )
    return etree.tostring(root, encoding="unicode", pretty_print=True)

def build_create_user_request(u: CaaisUser, _xmlns: str|None = None) -> str:
    nsmap = {None: _xmlns or xmlns()}
    root = etree.Element(
        "CreateUserRequest",
        nsmap=nsmap,
        attrib={"object-id": u.username or ""}
    )

    etree.SubElement(root, "titulPred", nsmap=nsmap).text = u.tituly_pred or ""
    etree.SubElement(root, "firstname", nsmap=nsmap).text = u.jmeno
    etree.SubElement(root, "surname", nsmap=nsmap).text = u.prijmeni
    etree.SubElement(root, "titulZa", nsmap=nsmap).text = u.tituly_za or ""
    etree.SubElement(root, "password", nsmap=nsmap).text = "password" # ignored but length 5–20 or 7–20 required by XSD

    # Email
    if u.email:
        email_elem = etree.SubElement(root, "email", nsmap=nsmap)
        item = etree.SubElement(email_elem, "item", nsmap=nsmap)
        etree.SubElement(item, "type", nsmap=nsmap).text = "1"
        etree.SubElement(item, "email", nsmap=nsmap).text = u.email

    # Telefon
    if u.telefon or u.mobil:
        tel_elem = etree.SubElement(root, "telephoneNumber", nsmap=nsmap)
        add_phone = lambda typ, number: (
            (item := etree.SubElement(tel_elem, "item", nsmap=nsmap),
             setattr(etree.SubElement(item, "type", nsmap=nsmap), "text", typ),
             setattr(etree.SubElement(item, "number", nsmap=nsmap), "text", number))
        )
        if u.telefon:
            add_phone("1", u.telefon)
        if u.mobil:
            add_phone("2", u.mobil)

    # Certifikát
    if u.cert_sn and u.cert_ca:
        cert_elem = etree.SubElement(root, "clientCertificate", nsmap=nsmap)
        item = etree.SubElement(cert_elem, "item", nsmap=nsmap)
        etree.SubElement(item, "type", nsmap=nsmap).text = "V"
        etree.SubElement(item, "number", nsmap=nsmap).text = u.cert_sn or ""
        etree.SubElement(item, "issuer", nsmap=nsmap).text = u.cert_ca or ""

    return etree.tostring(root, encoding="unicode", pretty_print=True)


def build_identify_against_rob_request(object_id: str, identification_card_number: str):
    nsmap ={None: xmlns(WS11)}
    root = etree.Element(
        "IdentifyAgainstRobRequest",
        nsmap=nsmap,

    )
    etree.SubElement(root, "username", nsmap=nsmap).text = object_id
    etree.SubElement(root, "identificationCard", nsmap=nsmap, attrib={"type": "ID"}).text = identification_card_number

    return etree.tostring(root, encoding="unicode", pretty_print=True)


def call_web_service(xml: str, endpoint: str, cert: tuple[str, str] | None = None, auth: tuple[str, str] | None = None) -> requests.Response:
    """
    Volá webovou službu s XML payloadem. Verze webové služby je určena aktivní konfigurací.
    - U webových služeb verze 1.0 musí být pro HTTP Basic Auth zadáno auth jako argument či v konfiguraci.
    - U webových služeb verze 1.1 musí být pro TLS Auth zadáno cert jako argument či v konfiguraci.

    :param xml: XML payload
    :param endpoint: url endpointu pro volání webové služby
    :param cert: tuple (certifikát, soukromý klíč) pro TLS autentizaci, oboje v PEM formátu
    :param auth: tuple (uživatelské jméno, heslo) pro HTTP Basic Auth
    :return: odpověď
    """

    headers = {"Content-Type": "text/xml"}

    logger.debug("Request endpoint: %s", endpoint)
    logger.debug("Request headers: %s", headers)
    logger.debug("Request body:\n%s", xml)

    if Config.is_WS11():
        use_cert = cert or Config.credentials["cert"]
        assert use_cert and all(use_cert), "Pro WS11 musí být zadán certifikát."
        response = requests.post(
            endpoint,
            headers=headers,
            data=xml.encode("utf-8"),
            cert=use_cert,
            verify=True  # ověřuje serverový certifikát
        )
    elif Config.is_WS10():
        use_auth = auth or Config.credentials["auth"]
        assert use_auth and all(use_auth), "Pro WS10 musí být zadáno uživatelské jméno a heslo."
        response = requests.post(
            endpoint,
            headers=headers,
            data=xml.encode("utf-8"),
            auth=use_auth,
            verify=True  # ověřuje serverový certifikát
        )
    else:
        assert False, "Nedefinovaná WS."

    logger.debug("Response status: %s", response.status_code)
    logger.debug("Response headers: %s", response.headers)
    logger.debug("Response body:\n%s", response.text)

    response.raise_for_status()
    return response
