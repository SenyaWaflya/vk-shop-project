"""Run only against the isolated dev.py demo."""

import os
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright


@pytest.mark.skipif(os.getenv('SHOP_E2E') != '1', reason='Start dev.py, then set SHOP_E2E=1')
def test_browser_flow():
    directory = Path('docs/screens') if os.getenv('SAVE_SCREENSHOTS') == '1' else Path('.local/screens')
    directory.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        page = browser.new_page(viewport={'width': 760, 'height': 785}, device_scale_factor=1.5, locale='ru-RU')
        page.set_default_timeout(7000)

        def click(label):
            page.locator('article').last.get_by_role('button', name=label, exact=True).click()

        def screen(file):
            page.screenshot(path=str(directory / (file + '.png')))

        def check(text):
            expect(page.locator('article').last).to_contain_text(text)

        page.goto('http://127.0.0.1:18504')
        check('Управление магазином')
        click('Добавить товар')
        check('Введите')
        page.get_by_label('Сообщение').fill(f'Линия; Тест {uuid4().hex[:5]} 128 ГБ; 19990; 3')
        page.get_by_text('Отправить').click()
        check('Скрыт')
        click('Загрузить фото')
        check('Пришлите фото')
        buf = BytesIO()
        Image.new('RGB', (16, 16), 'white').save(buf, 'PNG')
        page.locator('#file').set_input_files({'name': 'test.png', 'mimeType': 'image/png', 'buffer': buf.getvalue()})
        check('загружено')
        click('Опубликовать')
        check('Опубликован')
        screen('admin')
        click('Снять с продажи')
        check('Скрыт')
        page.goto('http://127.0.0.1:18503')
        check('Магазин смартфонов')
        click('Каталог')
        check('Выберите бренд')
        click('Орбита')
        check('Выберите модель')
        click('S 128 ГБ')
        check('В наличии')
        screen('catalog')
        click('+ 1')
        check('Выбрано  2')
        click('Сохранить количество')
        check('69 980,00')
        click('Оформить заказ')
        check('Подтвердите состав')
        screen('cart')
        click('Подтвердить заказ')
        check('Создан')
        click('Перейти к оплате')
        check('К оплате')
        with page.expect_popup() as payment:
            page.locator('article').last.get_by_role('link', name='Оплатить').click()
        other = payment.value
        expect(other.locator('body')).to_contain_text('69980.00')
        other.get_by_role('button', name='Подтвердить').click()
        expect(other.locator('body')).to_contain_text('SUCCEEDED')
        other.close()
        click('Проверить оплату')
        check('Оплачен')
        screen('paid')
        click('Мои заказы')
        check('Оплачен')
        browser.close()
