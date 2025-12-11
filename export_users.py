#!/usr/bin/env python3
"""
Skript načte uživatele z CAAIS a uloží jejích základní údaje do CSV souboru..

Autor: ⓒ 2025 Richard Chudoba, Digitální a informační agentura
Licence: European Union Public Licence (EUPL v1.2) – https://eupl.eu/1.2/cs/
"""

import argparse
import logging
import csv
import caaisws
from dataclasses import asdict
from caaisws import add_common_args, call_web_service, Config
from caaisws import (build_get_user_list_request, parse_get_user_list_response,
                     build_get_user_request, parse_get_user_response)

logger = logging.getLogger(caaisws.DEFAULT_LOGGER_NAME)

def get_existing_user_list():
    existing_users = []
    index = 1

    while True:
        xml_request = build_get_user_list_request(index)
        response = call_web_service(xml_request, caaisws.endpoint(1))
        total, new_users = parse_get_user_list_response(response.text)

        if len(new_users) == 0:
            break

        existing_users += new_users
        index += caaisws.USER_LIST_PAGE_SIZE

    assert total == len(existing_users), f"Celkový počet uživatelů ({total}) neodpovídá vrácenému počtu uživatelů ({len(existing_users)})"
    return existing_users


def get_existing_users(usernames):
    users = []
    for username in usernames:
        xml_request = build_get_user_request(username)
        response = call_web_service(xml_request, caaisws.endpoint(1))
        existing_user = parse_get_user_response(response.text)
        existing_user.username = username
        users.append(existing_user)
    return users


def write_output_csv(filename: str, users: list[caaisws.CaaisUser]):
    if not users:
        return

    fieldnames = list(asdict(users[0]).keys())
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";", quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for user in users:
            writer.writerow(asdict(user))


def main():
    parser = argparse.ArgumentParser(description="Zapiš všechny uživatele CAAIS dané organizace do CSV souboru.")
    parser.add_argument("csvfile", help="Cesta k CSV souboru pro zapsání uživatelů")
    add_common_args(parser)
    Config.parse_args(parser)
    Config.setup_log(logger)

    if Config.args.dry_run:
        pass
    else:
        try:
            existing_user_list = get_existing_user_list()
            existing_users = get_existing_users(existing_user_list)
            write_output_csv(Config.args.csvfile, existing_users)
        except Exception as e:
            logger.error(f"Chyba: {e}")

if __name__ == "__main__":
    main()
