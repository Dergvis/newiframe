#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
УНИВЕРСАЛЬНЫЙ extractor zakupki.gov.ru

Извлекает:
- Контактные данные (любая верстка)
- Ссылку на Заказчика
- Регистрационные данные Заказчика
- Сохраняет результат в customer_info.json

Поддержка:
ea44 / ok504 / zk20 / zp504 / 223

Логи:
- stdout
- job_dir/contacts_parser.log
"""

import argparse
import asyncio
import json
import datetime
import re
import sys
import logging
import traceback
from pathlib import Path
from typing import Optional, Tuple, Dict

from playwright.async_api import async_playwright, Page, BrowserContext


# =========================
# CLI
# =========================

def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--purchase-id", required=True)
    p.add_argument("--job-dir", required=True)
    p.add_argument("--headless", action="store_true", default=True)
    return p.parse_args()


# =========================
# Logging
# =========================

def setup_logging(job_dir: Path):
    log_file = job_dir / "contacts_parser.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )
    logging.info("=== CONTACTS PARSER STARTED ===")
    logging.info("Log file: %s", log_file)


# =========================
# URL helpers
# =========================

COMMON_INFO_TEMPLATES = (
    "https://zakupki.gov.ru/epz/order/notice/ea44/view/common-info.html?regNumber={id}",
    "https://zakupki.gov.ru/epz/order/notice/ok504/view/common-info.html?regNumber={id}",
    "https://zakupki.gov.ru/epz/order/notice/zk20/view/common-info.html?regNumber={id}",
    "https://zakupki.gov.ru/epz/order/notice/zp504/view/common-info.html?regNumber={id}",
)

NOTICE223_TEMPLATE = (
    "https://zakupki.gov.ru/epz/order/notice/notice223/common-info.html?noticeInfoId={id}"
)

REGNUMBER_RE = re.compile(r"\b(\d{19})\b")
NOTICE223_RE = re.compile(r"[?&]noticeInfoId=(\d+)")


def build_start_urls(purchase_id: str) -> list[str]:
    if purchase_id.startswith("http"):
        return [purchase_id]

    m223 = NOTICE223_RE.search(purchase_id)
    if m223:
        return [NOTICE223_TEMPLATE.format(id=m223.group(1))]

    m = REGNUMBER_RE.search(purchase_id)
    if m:
        return [t.format(id=m.group(1)) for t in COMMON_INFO_TEMPLATES]

    return [purchase_id]


# =========================
# Playwright
# =========================

async def setup_context(pw, headless: bool) -> BrowserContext:
    browser = await pw.chromium.launch(headless=headless)
    return await browser.new_context(
        locale="ru-RU",
        viewport={"width": 1280, "height": 800},
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
    )


# =========================
# UNIVERSAL EXTRACTORS
# =========================

async def extract_all_sections(page: Page) -> Dict[str, str]:
    """
    Собирает ВСЕ section__title → section__info на странице
    """
    data = {}
    sections = page.locator("section.blockInfo__section")

    count = await sections.count()
    for i in range(count):
        sec = sections.nth(i)
        try:
            title = (await sec.locator(".section__title").inner_text()).strip()
            info = (await sec.locator(".section__info").inner_text()).strip()
            info = info.replace("\n", " ")
            if title:
                data[title] = info
        except Exception:
            continue

    logging.info("Collected %d sections from page", len(data))
    return data


def classify_contact_fields(all_fields: Dict[str, str]) -> Dict[str, str]:
    CONTACT_KEYS = (
        "Адрес",
        "телефон",
        "электронной",
        "Email",
        "e-mail",
        "факс",
        "контакт",
        "ответственное",
    )

    contacts = {}
    for k, v in all_fields.items():
        key_lower = k.lower()
        if any(x.lower() in key_lower for x in CONTACT_KEYS):
            contacts[k] = v

    return contacts


async def extract_customer_link(page: Page) -> Tuple[Optional[str], Optional[str]]:
    """
    Ищем ссылку на организацию-заказчика.
    1) Приоритет — ссылка после слова «Заказчик»
    2) Fallback — первая ссылка на organization/view/info.html
    """

    # 1️⃣ Строго после заголовка "Заказчик"
    link = page.locator(
        "xpath=//span[contains(normalize-space(),'Заказчик')]/following::a[contains(@href,'/organization/view/info.html')]"
    )

    if await link.count():
        first = link.first
        url = await first.get_attribute("href")
        name = (await first.inner_text()).strip()

        logging.info("Customer link found (by 'Заказчик'): %s", url)
        return url, name

    # 2️⃣ Fallback — первая попавшаяся организация
    link = page.locator("a[href*='/organization/view/info.html']").first

    if await link.count():
        url = await link.get_attribute("href")
        name = (await link.inner_text()).strip()

        logging.warning("Customer link found by fallback: %s", url)
        return url, name

    logging.warning("Customer link NOT found at all")
    return None, None



# =========================
# MAIN
# =========================

async def run(purchase_id: str, job_dir: Path, headless: bool):
    result = {
        "contact_info": {},
        "customer": {},
        "meta": {},
    }

    async with async_playwright() as pw:
        ctx = await setup_context(pw, headless)
        page = await ctx.new_page()

        opened = False
        for url in build_start_urls(purchase_id):
            try:
                logging.info("OPEN URL: %s", url)
                await page.goto(url, timeout=40_000)
                if await page.locator("section.blockInfo__section").count():
                    opened = True
                    result["meta"]["source_url"] = page.url
                    break
            except Exception as e:
                logging.warning("Failed URL %s: %s", url, e)

        if not opened:
            raise RuntimeError("Не удалось открыть карточку закупки")

        all_fields = await extract_all_sections(page)
        result["contact_info"] = classify_contact_fields(all_fields)

        logging.info(
            "Contact fields detected: %d",
            len(result["contact_info"])
        )

        customer_url, customer_name = await extract_customer_link(page)
        result["customer"]["name"] = customer_name
        result["customer"]["url"] = customer_url

        if customer_url:
            logging.info("OPEN CUSTOMER: %s", customer_url)
            await page.goto(customer_url, timeout=40_000)
            result["customer"]["registration_data"] = await extract_all_sections(page)
        else:
            logging.warning("Customer link NOT found")
            result["customer"]["registration_data"] = {}

        await ctx.close()

    result["meta"]["parsed_at"] = datetime.datetime.utcnow().isoformat()

    out = job_dir / "customer_info.json"
    out.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    logging.info("Saved JSON: %s", out)


# =========================
# ENTRY
# =========================

def main():
    args = parse_args()
    job_dir = Path(args.job_dir)
    job_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(job_dir)

    try:
        asyncio.run(run(args.purchase_id, job_dir, args.headless))
        logging.info("=== CONTACTS PARSER FINISHED OK ===")
    except Exception:
        logging.error("FATAL ERROR")
        logging.error(traceback.format_exc())
        sys.exit(1)


if __name__ == "__main__":
    main()
