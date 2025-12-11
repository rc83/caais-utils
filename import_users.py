#!/usr/bin/env python3
"""
Skript vytvoří uživatele v CAAIS na základě CSV souboru.

Autor: ⓒ 2025 Richard Chudoba, Digitální a informační agentura
Licence: European Union Public Licence (EUPL v1.2) – https://eupl.eu/1.2/cs/
"""

import argparse
import logging
import csv
import caaisws
from dataclasses import asdict
from caaisws import add_common_args, call_web_service, Config, CaaisUser
from caaisws import (build_create_user_request, parse_create_user_response,
                     build_identify_against_rob_request, parse_response)

logger = logging.getLogger(caaisws.DEFAULT_LOGGER_NAME)


def read_csv(cesta: str) -> list[caaisws.CaaisUser]:
    uzivatele = []
    with open(cesta, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f, delimiter=';')
        for row in reader:
            uzivatele.append(
                CaaisUser(
                    username=row['username'],
                    jmeno=row['jmeno'],
                    prijmeni=row['prijmeni'],
                    email=row['email'],
                    mobil=row['mobil'],
                    telefon=row['telefon'],
                    tituly_pred=row['tituly_pred'],
                    tituly_za=row['tituly_za'],
                    cert_ca=row['cert_ca'],
                    cert_sn=row['cert_sn'],
                    cislo_op=row['cislo_op']
                )
            )
    return uzivatele


class UserBlacklist():
    blacklist_usernames: set = {}
    blacklist_emails: set = {}

    def  __init__(self, filename):
        if filename:
            blacklist = read_csv(Config.args.blacklist)
            self.blacklist_usernames = {u.username.lower() for u in blacklist if u.username}
            self.list_emails = {u.email.lower() for u in blacklist if u.email}

    def has(self, user: CaaisUser):
        return ((user.username and user.username.lower() in self.blacklist_usernames)
                or (user.email and user.email.lower() in self.blacklist_emails))


def write_output_csv(file, user_obj: CaaisUser, object_id: str):
    base_dict = asdict(user_obj)
    fieldnames = ["object_id"] + list(base_dict.keys())
    writer = csv.DictWriter(file, fieldnames=fieldnames)
    if file.tell() == 0:
        writer.writeheader()
    row = dict(base_dict)
    row["object_id"] = object_id
    writer.writerow(row)


def main():
    parser = argparse.ArgumentParser(description="Založ uživatele v CAAIS z CSV souboru.")
    parser.add_argument("in_csvfile", help="Cesta k CSV souboru s údaji uživatelů")
    parser.add_argument("out_csvfile", help="Cesta k CSV souboru s výstupem")
    add_common_args(parser)
    parser.add_argument("--blacklist", help="Cesta k CSV souboru s blacklistem uživatelů; tací uživatelé budou přeskočeni", required=False)

    Config.parse_args(parser)
    Config.setup_log(logger)

    users = read_csv(Config.args.in_csvfile)
    blacklist = UserBlacklist(Config.args.blacklist)

    if Config.args.dry_run:
        for index, user in enumerate(users, start = 1):
            logger.info(f"Načítám uživatele    {index: 4}: {user.log_str()}")
            if blacklist.has(user):
                logger.info(f"Přeskakuji uživatele {index: 4}: {user.log_str()}")
                continue
            try:
                logger.info(f"Zakládám uživatele   {index: 4}: {user.log_str()}")
                print(build_create_user_request(user))
                object_id = user.username
                if user.cislo_op:
                    logger.info(f"Ztotožňuji uživatele {index: 4}: {user.log_str()} s username {object_id}")
                    print(build_identify_against_rob_request(object_id, user.cislo_op))
            except Exception as e:
                logger.error(f"Chyba při zpracování uživatele {index: 4}: {user.log_str()}: {e}")
    else:
        with open(Config.args.out_csvfile, "a", newline='', encoding="utf-8") as f_out:
            for index, user in enumerate(users, start=1):
                logger.info(f"Načítám uživatele    {index: 4}: {user.log_str()}")
                if blacklist.has(user):
                    logger.info(f"Přeskakuji uživatele {index: 4}: {user.log_str()}")
                    continue
                try:
                    logger.info(f"Zakládám uživatele   {index: 4}: {user.log_str()}")
                    xml_request = build_create_user_request(user)
                    xml_response = call_web_service(xml_request, caaisws.endpoint(ws_family = 1))
                    object_id = parse_create_user_response(xml_response.text)
                    write_output_csv(f_out, user, object_id)
                    logger.info(f"Založen uživatel    {index: 4}: {user.log_str()} jako {object_id}")

                    if Config.is_WS11() and user.cislo_op:
                        logger.info(f"Ztotožňuji uživatele {index: 4}: {user.log_str()} s username {object_id}")
                        xml_request = build_identify_against_rob_request(object_id, user.cislo_op)
                        xml_response = call_web_service(xml_request, caaisws.endpoint(ws_family = 2))
                        parse_response(xml_response.text, 'IdentifyAgainstRobResponse')
                        logger.info(f"Ztotožněn uživatel  {index: 4}: {user.log_str()} s username {object_id}")
                except Exception as e:
                    logger.error(f"Chyba při zakládání uživatele {index}: {user.log_str()}: {e}")

if __name__ == "__main__":
    main()
