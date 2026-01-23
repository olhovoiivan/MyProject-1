import asyncio
import httpx
import requests
import time

URLS = [
    "http://127.0.0.1:8000/",
    "http://127.0.0.1:8000/admin-panel/",
    "http://127.0.0.1:8000/teacher-panel/?name=Петров П.П.",
]

# 1. СИНХРОННИЙ ТЕСТ (Requests)
def run_sync_test():
    print("--- ЗАПУСК СИНХРОННОГО ТЕСТУ ---")
    start_total = time.perf_counter()

    for url in URLS:
        start_single = time.perf_counter()
        try:
            r = requests.get(url)
            end_single = time.perf_counter()
            print(f"Запит до {url.split('/')[-2] or 'Home'}: {end_single - start_single:.4f} сек")
        except Exception as e:
            print(f"Помилка на {url}: {e}")

    end_total = time.perf_counter()
    print(f"ЗАГАЛЬНИЙ ЧАС (SYNC): {end_total - start_total:.4f} сек\n")
    return end_total - start_total


# 2. АСИНХРОННИЙ ТЕСТ (HTTPX)
async def run_async_test():
    print("--- ЗАПУСК АСИНХРОННОГО ТЕСТУ ---")
    async with httpx.AsyncClient() as client:
        start_total = time.perf_counter()

        # Запускаємо всі запити паралельно
        tasks = [client.get(url) for url in URLS]
        responses = await asyncio.gather(*tasks)

        end_total = time.perf_counter()

        for url, resp in zip(URLS, responses):
            print(f"Запит до {url.split('/')[-2] or 'Home'}: Виконано паралельно")

        print(f"ЗАГАЛЬНИЙ ЧАС (ASYNC): {end_total - start_total:.4f} сек\n")
        return end_total - start_total


if __name__ == "__main__":
    print("Тестування продуктивності Django-додатка\n")

    # Запускаємо синхронно
    sync_time = run_sync_test()

    # Запускаємо асинхронно
    async_time = asyncio.run(run_async_test())

    # Порівняння
    diff = sync_time - async_time
    if diff > 0:
        print(f"Результат: Асинхронний підхід швидший на {diff:.4f} сек! 🚀")
    else:
        print("Результат: Синхронний підхід виявився швидшим або однаковим.")