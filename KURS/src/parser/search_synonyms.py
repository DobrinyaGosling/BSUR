import aiohttp
import asyncio
import re
from typing import List

cookies = {
    'beget': 'begetok',
    'win_cb': '1',
}

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'ru-RU,ru;q=0.8,en-US;q=0.5,en;q=0.3',
}

def transliterate(text: str) -> str:
    mapping = {
        'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'e',
        'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm',
        'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
        'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch',
        'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya',
        'А': 'A', 'Б': 'B', 'В': 'V', 'Г': 'G', 'Д': 'D', 'Е': 'E', 'Ё': 'E',
        'Ж': 'Zh', 'З': 'Z', 'И': 'I', 'Й': 'Y', 'К': 'K', 'Л': 'L', 'М': 'M',
        'Н': 'N', 'О': 'O', 'П': 'P', 'Р': 'R', 'С': 'S', 'Т': 'T', 'У': 'U',
        'Ф': 'F', 'Х': 'Kh', 'Ц': 'Ts', 'Ч': 'Ch', 'Ш': 'Sh', 'Щ': 'Shch',
        'Ъ': '', 'Ы': 'Y', 'Ь': '', 'Э': 'E', 'Ю': 'Yu', 'Я': 'Ya'
    }
    return ''.join(mapping.get(ch, ch) for ch in text)


def clean_synonym(raw: str) -> str:
    """
    Убирает рейтинги в любом виде:
    - [84] - квадратные скобки
    - 41 - просто цифры в конце
    - 42 - цифры без пробела
    - 40 - хвосты
    """
    cleaned = re.sub(r'\[\d+\]', '', raw)
    cleaned = re.sub(r'\d+$', '', cleaned)
    cleaned = re.sub(r'\s+\d+$', '', cleaned)
    cleaned = cleaned.strip()
    cleaned = re.sub(r'\d+$', '', cleaned)

    return cleaned


def get_first_letter_translit(word: str) -> str:
    """Возвращает транслит первой буквы слова"""
    if not word:
        return ''
    first = word[0].lower()
    mapping = {
        'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'e',
        'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm',
        'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
        'ф': 'f', 'х': 'h', 'ц': 'c', 'ч': 'ch', 'ш': 'sh', 'щ': 'sh',
        'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya'
    }
    return mapping.get(first, first)


async def fetch_synonyms(session: aiohttp.ClientSession, word: str, limit: int = 2) -> List[str]:
    """
    получает синонимы для одного слова
    """

    if re.search(r'[а-яА-ЯёЁ]', word):
        word_latin = transliterate(word.lower())
    else:
        word_latin = word.lower()

    if re.search(r'[а-яА-ЯёЁ]', word):
        first_letter = get_first_letter_translit(word)
    else:
        first_letter = word_latin[0] if word_latin else ''

    url = f"https://synonyms.su/{first_letter}/{word_latin}"

    try:
        async with session.get(url, headers=headers, cookies=cookies) as response:
            if response.status == 404:
                return []

            response.raise_for_status()
            html = await response.text()

            if 'set_cookie' in html and 'beget' in html:
                return []

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, 'html.parser')
            table = soup.find('table')

            if not table:
                return []

            rows = table.find_all('tr')[1:]
            synonyms = []

            for row in rows:
                cells = row.find_all('td')
                if len(cells) >= 2:
                    raw_synonym = cells[1].get_text(strip=True)
                    cleaned = clean_synonym(raw_synonym)
                    if cleaned and len(cleaned) > 1:
                        synonyms.append(cleaned)
                        if len(synonyms) >= limit:
                            break

            return synonyms

    except Exception as e:
        print(f"Ошибка для '{word}': {e}")
        return []


async def get_synonyms_batch(words: List[str], limit: int = 2, max_concurrent: int = 10) -> dict:
    """
    Асинхронно получает синонимы для нескольких слов
    words: список слов
    limit: сколько синонимов на слово
    max_concurrent: максимум одновременных запросов
    """
    connector = aiohttp.TCPConnector(limit=max_concurrent)
    timeout = aiohttp.ClientTimeout(total=30)

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        tasks = [fetch_synonyms(session, word, limit) for word in words]
        results = await asyncio.gather(*tasks)

    return {word: syns for word, syns in zip(words, results)}
