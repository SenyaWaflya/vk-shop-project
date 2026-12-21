import re
import subprocess
from io import BytesIO
from math import hypot
from pathlib import Path
from xml.etree import ElementTree as et
from xml.etree.ElementTree import Element as El
from xml.etree.ElementTree import SubElement as Sub
from zipfile import ZipFile

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

out = Path(__file__).resolve().parents[1] / 'docs' / 'A3'
wk = out.parent / 'figures'
out.mkdir(parents=True, exist_ok=True)
wk.mkdir(parents=True, exist_ok=True)

for style, face in [('a', 'Arial'), ('b', 'Arial Bold')]:
    fm.registerFont(TTFont(style, '/System/Library/Fonts/Supplemental/' + face + '.ttf'))
C = '#18324A'
B = '#145995'
T = '#056959'
R = '#944525'
G = '#39556C'
L = '#8CA7BB'
BL = '#EAF3FF'
TL = '#E5F6F1'
RL = '#FFF1E9'
GL = '#F1F5F9'
W = '#FFFFFF'
GRID = '#B6CAD9'
figs = []


def n(v):
    return str(round(v, 3)).removesuffix('.0')


class Diagram:
    def __init__(self, key, name, w, h):
        self.key = key
        self.name = name
        self.w = w
        self.h = h
        self.ops = []
        self.notes = []
        figs.append(self)

    def shape(self, typ, x, y, w, h, fill=W, stroke=C, sw=2.3, r=0):
        self.ops.append(('shape', typ, x, y, w, h, fill, stroke, sw, r))

    def box(self, x, y, w, h, fill=W, stroke=C, sw=2.3, r=0):
        self.shape('box', x, y, w, h, fill, stroke, sw, r)

    def circ(self, x, y, rad, fill=C, stroke=C, sw=2):
        self.shape('ellipse', x, y, rad * 2, rad * 2, fill, stroke, sw, 0)

    def rh(self, x, y, w, h, fill=W, stroke=C, sw=2.3):
        self.shape('rhombus', x, y, w, h, fill, stroke, sw, 0)

    def text(self, x, y, s, fs=23, b=False, c=C, align='center', mx=0, lh=1.2, bg=None):
        lines = s.split('\n')
        face = 'b' if b else 'a'

        def measure():
            return max(fm.stringWidth(line, face, fs) for line in lines)

        f0 = fs
        while mx and measure() > mx:
            fs -= 0.25
        if fs < f0 - 1.6:
            self.notes.append((s, f0, fs))
        for i, t in enumerate(lines):
            cy = y + (i - (len(lines) - 1) / 2) * fs * lh
            width = fm.stringWidth(t, face, fs)
            cx = x + {'left': width / 2, 'right': -width / 2, 'center': 0}[align]
            assert (
                cx - width / 2 >= -1
                and cx + width / 2 <= self.w + 1
                and cy + fs / 2 <= self.h + 1
                and cy - fs / 2 >= -1
            ), (self.key, t, cx, cy, width)
            if bg:
                self.box(cx, cy, width + 12, fs * 1.12, bg, None, 0)
            self.ops.append(('text', cx, cy, t, fs, b, c, width))

    def line(self, pts, arrow=True, c=G, sw=2.45, sz=13, dash=False):
        self.ops.append(('line', pts, arrow, c, sw, sz, dash))

    def arrow(self, x, y, X, Y, **kw):
        self.line([(x, y), (X, Y)], **kw)

    def rule(self, x, y, X, Y, c=GRID, sw=1.6, **kw):
        self.line([(x, y), (X, Y)], False, c, sw, **kw)

    def node(self, x, y, w, h, s, sub=None, kind='normal', r=12, fs=24, ss=21):
        col, fill = {'normal': (C, W), 'blue': (B, BL), 'teal': (T, TL), 'warm': (R, RL), 'grey': (G, GL)}[kind]
        self.box(x, y, w, h, fill, col, 2.4, r)
        if sub is None:
            self.text(x, y, s, fs, True, col, mx=w - 20)
        else:
            hh = (s.count('\n') + 1) * fs * 1.16 + 9 + (sub.count('\n') + 1) * ss * 1.19
            self.text(x, y - hh / 2 + (s.count('\n') + 1) * fs * 0.58, s, fs, True, col, mx=w - 18, lh=1.16)
            self.text(x, y + hh / 2 - (sub.count('\n') + 1) * ss * 0.595, sub, ss, False, C, mx=w - 18, lh=1.19)

    def start(self, x, y):
        self.circ(x, y, 12)

    def end(self, x, y):
        self.circ(x, y, 18, W, C, 2.6)
        self.circ(x, y, 10)

    def pdf(self, cv, scale=1, ox=0, oy=0):
        cv.saveState()
        cv.translate(ox, oy)
        cv.scale(scale, scale)
        H = self.h
        cv.setLineJoin(1)
        cv.setLineCap(1)
        for o in self.ops:
            if o[0] == 'shape':
                _, typ, x, y, w, h, fill, stroke, sw, r = o
                if fill:
                    cv.setFillColor(HexColor(fill))
                if stroke:
                    cv.setStrokeColor(HexColor(stroke))
                    cv.setLineWidth(sw)
                k = dict(fill=int(bool(fill)), stroke=int(bool(stroke)))
                if typ == 'ellipse':
                    cv.ellipse(x - w / 2, H - y - h / 2, x + w / 2, H - y + h / 2, **k)
                elif typ == 'rhombus':
                    p = cv.beginPath()
                    p.moveTo(x - w / 2, H - y)
                    p.lineTo(x, H - y + h / 2)
                    p.lineTo(x + w / 2, H - y)
                    p.lineTo(x, H - y - h / 2)
                    p.close()
                    cv.drawPath(p, **k)
                elif r:
                    cv.roundRect(x - w / 2, H - y - h / 2, w, h, r, **k)
                else:
                    cv.rect(x - w / 2, H - y - h / 2, w, h, **k)
            elif o[0] == 'text':
                _, x, y, t, fs, b, c, width = o
                cv.setFont('b' if b else 'a', fs)
                cv.setFillColor(HexColor(c))
                cv.drawString(x - width / 2, H - y - fs * 0.344, t)
            else:
                _, pts, arrow, c, sw, sz, dash = o
                cv.setStrokeColor(HexColor(c))
                cv.setLineWidth(sw)
                cv.setDash([9, 7] if dash else [])
                pp = list(pts)
                if arrow:
                    (x0, y0), (x1, y1) = pp[-2:]
                    m = hypot(x1 - x0, y1 - y0)
                    assert m > sz
                    nx, ny = (x1 - x0) / m, (y1 - y0) / m
                    x2 = x1 - sz * nx
                    y2 = y1 - sz * ny
                    pp[-1] = (x2 + nx * 1, y2 + ny * 1)
                    a = cv.beginPath()
                    a.moveTo(x1, H - y1)
                    a.lineTo(x2 - ny * sz * 0.4, H - y2 - nx * sz * 0.4)
                    a.lineTo(x2 + ny * sz * 0.4, H - y2 + nx * sz * 0.4)
                    a.close()
                    cv.setFillColor(HexColor(c))
                    cv.drawPath(a, stroke=0, fill=1)
                p = cv.beginPath()
                p.moveTo(pp[0][0], H - pp[0][1])
                for x, y in pp[1:]:
                    p.lineTo(x, H - y)
                cv.drawPath(p, stroke=1, fill=0)
                cv.setDash([])
        cv.restoreState()

    def svg(self):
        root = El(
            'svg',
            xmlns='http://www.w3.org/2000/svg',
            width=n(self.w),
            height=n(self.h),
            viewBox=f'0 0 {self.w} {self.h}',
            style='background:#fff;font-family:Arial,sans-serif;stroke-linejoin:round;stroke-linecap:round',
        )
        Sub(root, 'title').text = self.name

        def xy(x, y):
            return {'x': n(x), 'y': n(y)}

        def pt(pts):
            return ' '.join(n(x) + ',' + n(y) for x, y in pts)

        for o in self.ops:
            if o[0] == 'shape':
                _, typ, x, y, w, h, fill, stroke, sw, r = o
                ks = {'fill': fill or 'none', 'stroke': stroke or 'none', 'stroke-width': n(sw)}
                if typ == 'ellipse':
                    Sub(root, 'ellipse', cx=n(x), cy=n(y), rx=n(w / 2), ry=n(h / 2), **ks)
                elif typ == 'rhombus':
                    Sub(
                        root,
                        'polygon',
                        points=pt([(x - w / 2, y), (x, y - h / 2), (x + w / 2, y), (x, y + h / 2)]),
                        **ks,
                    )
                else:
                    Sub(root, 'rect', **xy(x - w / 2, y - h / 2), width=n(w), height=n(h), rx=n(r), **ks)
            elif o[0] == 'text':
                _, x, y, t, fs, b, c, width = o
                Sub(
                    root,
                    'text',
                    **xy(x, y + fs * 0.344),
                    **{
                        'font-family': 'Arial, sans-serif',
                        'font-size': n(fs),
                        'font-weight': 'bold' if b else 'normal',
                        'text-anchor': 'middle',
                        'fill': c,
                    },
                ).text = t
            else:
                _, pts, arrow, c, sw, sz, dash = o
                pp = list(pts)
                if arrow:
                    (x0, y0), (x1, y1) = pp[-2:]
                    m = hypot(x1 - x0, y1 - y0)
                    nx, ny = (x1 - x0) / m, (y1 - y0) / m
                    x2 = x1 - sz * nx
                    y2 = y1 - sz * ny
                    pp[-1] = (x2 + nx, y2 + ny)
                    Sub(
                        root,
                        'polygon',
                        points=pt(
                            [
                                (x1, y1),
                                (x2 - ny * sz * 0.4, y2 + nx * sz * 0.4),
                                (x2 + ny * sz * 0.4, y2 - nx * sz * 0.4),
                            ]
                        ),
                        fill=c,
                    )
                Sub(
                    root,
                    'polyline',
                    points=pt(pp),
                    **{
                        'fill': 'none',
                        'stroke': c,
                        'stroke-width': n(sw),
                        'stroke-dasharray': '9 7' if dash else 'none',
                    },
                )
        et.ElementTree(root).write(out / (self.key + '.svg'), encoding='utf-8', xml_declaration=True)


def relational():
    d = Diagram('01-Database', 'Логическая схема базы данных', 1466, 1140)
    positions = {}

    def tab(x, y, w, name, fields, k=C):
        titles = {
            'users': 'Пользователь',
            'products': 'Товар',
            'carts': 'Корзина',
            'cart_items': 'Позиция корзины',
            'orders': 'Заказ',
            'order_items': 'Позиция заказа',
            'payments': 'Платёж',
        }
        hh = 86
        step = 44
        h = hh + len(fields) * step
        d.box(x + w / 2, y + h / 2, w, h, W, k, 2.4)
        d.box(x + w / 2, y + hh / 2, w, hh, k, None)
        d.text(x + w / 2, y + 29, titles[name], 28, True, W, mx=w - 30)
        d.text(x + w / 2, y + 62, name, 22.5, False, W, mx=w - 30)
        for i, (tag, f, _typ) in enumerate(fields):
            yy = y + hh + i * step
            if tag:
                d.box(x + w / 2, yy + 22, w - 3, step - 1, TL if tag == 'UQ' else BL, None)
            if i:
                d.rule(x + 1, yy, x + w - 1, yy, GRID, 1.35)
            if tag:
                d.text(x + 34, yy + 22, tag, 22, True, T if tag == 'UQ' else B)
            xx = x + 78
            d.text(xx, yy + 22, f, 24, tag == 'PK', C, 'left', mx=w - 90)
            positions[(name, f)] = (x, x + w, yy + 22)

    def fk(parent, child, field, way, via=None, color=B, mark=True):
        a = positions[(parent, 'id')]
        b = positions[(child, field)]
        x, y = a[0 if way in ['l', 'll'] else 1], a[2]
        X, Y = b[1 if way in ['l', 'rr'] else 0], b[2]
        if via is None:
            assert y == Y
            d.arrow(x, y, X, Y, c=color, sw=3)
            d.text(x + (-17 if X < x else 17), y - 23, '1', 22, True, color)
            d.text(X + (17 if X < x else -17), Y - 23, 'N', 22, True, color)
        else:
            d.line([(x, y), (via, y), (via, Y), (X, Y)], c=color, sw=3)
            if mark:
                d.text(x + (-17 if via < x else 17), y - 23, '1', 22, True, color)
            d.text(X + (-17 if via < X else 17), Y - 23, 'N', 22, True, color)

    pk = ('PK', 'id', 'uuid')
    ts = [('', 'created_at', 'timestamp'), ('', 'updated_at', 'timestamp')]
    uid = ('FK', 'user_id', 'uuid')
    pid = ('FK', 'product_id', 'uuid')
    oid = ('FK', 'order_id', 'uuid')
    status = ('', 'status', 'text')
    q = ('', 'quantity', 'integer')
    num = 'numeric(12,2)'

    tab(66, 112, 382, 'users', [pk, ('UQ', 'vk_id', 'bigint'), *ts], B)
    tab(528, 68, 382, 'orders', [pk, uid, ('', 'total_amount', num), status, *ts])
    tab(
        1006,
        24,
        436,
        'payments',
        [
            pk,
            oid,
            ('', 'provider', 'text'),
            ('UQ', 'provider_payment_id', 'text'),
            ('', 'amount', num),
            ('', 'currency', 'text'),
            status,
            ('', 'confirmed_at', 'timestamp'),
            ('', 'confirmation_url', 'text'),
            ('UQ', 'idempotency_key', 'text'),
            *ts,
        ],
        T,
    )
    tab(66, 438, 382, 'carts', [pk, uid, status, *ts])
    tab(66, 806, 382, 'cart_items', [pk, ('FK', 'cart_id', 'uuid'), pid, q])
    tab(
        528,
        586,
        382,
        'products',
        [
            pk,
            ('', 'brand', 'text'),
            ('', 'title', 'text'),
            ('', 'price', num),
            q,
            ('', 'image_path', 'text'),
            ('', 'is_active', 'boolean'),
            *ts,
        ],
        B,
    )
    tab(1006, 762, 436, 'order_items', [pk, oid, pid, q, ('', 'price_at_purchase', num)])
    fk('users', 'orders', 'user_id', 'r')
    fk('orders', 'payments', 'order_id', 'r')
    fk('users', 'carts', 'user_id', 'll', 22)
    fk('carts', 'cart_items', 'cart_id', 'rr', 479)
    fk('orders', 'order_items', 'order_id', 'r', 969, mark=False)
    fk('products', 'cart_items', 'product_id', 'l', 497)
    fk('products', 'order_items', 'product_id', 'r', 942)
    d.circ(969, 176, 4.8, B, B, 1)

    def constraint(x, y, w, title):
        d.box(x + w / 2, y + 22, w, 44, TL, T, 1.8)
        d.text(x + w / 2, y + 22, title, 20, True, T, mx=w - 12)

    constraint(66, 1068, 382, 'UNIQUE (cart_id, product_id)')
    constraint(66, 744, 382, 'UNIQUE (user_id) при ACTIVE')
    constraint(1006, 638, 436, 'UNIQUE (order_id) при SUCCEEDED')
    constraint(1006, 682, 436, 'UNIQUE (order_id) при PENDING')
    constraint(528, 1068, 382, 'UNIQUE (brand, title)')


relational()


def architecture():
    d = Diagram('02-Architecture', 'Микросервисная архитектура и технологический стек', 1370, 1136)

    def pair(x, y1, y2, s, t, delta=26, fs=21.5, w=215, c=B):
        d.arrow(x - delta, y1, x - delta, y2, c=c, sw=2.8)
        d.arrow(x + delta, y2, x + delta, y1, c=G, sw=2.8)
        d.text(x - delta - 17, (y1 + y2) / 2, s, fs, False, c, 'right', mx=w, lh=1.16)
        d.text(x + delta + 17, (y1 + y2) / 2, t, fs, False, G, 'left', mx=w, lh=1.16)

    def block(x, y, w, h, title, technology, task, ink=B, fill=BL):
        d.box(x, y, w, h, fill, ink, 2.6, 13)
        d.text(x, y - h / 2 + 34, title, 27, True, ink, mx=w - 24)
        d.text(x, y - h / 2 + 72, technology, 23.5, True, C, mx=w - 25)
        d.text(x, y - h / 2 + 110, task, 22, False, C, mx=w - 22)

    for x, role, name, task in [
        (365, 'Покупатель', 'Бот покупателя', 'Каталог, корзина, заказы и оплата'),
        (1005, 'Администратор', 'Бот администратора', 'Управление товарами и фотографиями'),
    ]:
        d.node(x, 59, 452, 84, role, kind='normal', fs=27)
        pair(x, 101, 204, 'Команды', 'Сообщения', 26, 22)
        block(x, 274, 558, 140, name, 'Python 3.12  ·  VK API', task)
        pair(x, 344, 459, 'HTTP-запрос', 'Ответ JSON', 26, 22)
    d.box(685, 538, 1120, 158, C, C, 2.5, 16)
    d.text(685, 500, 'Основной сервис магазина', 30, True, W)
    d.text(685, 543, 'Python 3.12  ·  FastAPI  ·  HTTPX', 25, True, W)
    d.text(
        685, 583, 'Проверка прав и остатков, расчёт суммы, создание заказов и обработка платежей', 23, False, W, mx=1080
    )
    # Data access is a backend dependency, not an additional process.
    x1, x2, x3 = 232, 685, 1138
    pair(x1, 617, 737, 'Запрос', 'Результат', 19, 21.5, 165)
    block(x1, 807, 415, 140, 'Модуль доступа к БД', 'SQLAlchemy async', 'Миграции схемы через Alembic', G, GL)
    pair(x1, 877, 989, 'SQL-запрос', 'Данные', 19, 21.5, 165)
    d.node(x1, 1053, 415, 128, 'PostgreSQL', 'Данные магазина', 'normal', fs=27, ss=23)
    pair(x2, 617, 737, 'Файл или\nключ', 'Ключ или\nссылка', 19, 21.5, 167)
    block(x2, 807, 415, 140, 'Файловый сервис', 'FastAPI  ·  aioboto3', 'Загрузка и выдача изображений', G, GL)
    pair(x2, 877, 989, 'S3 API', 'Данные', 19, 21.5, 165)
    d.node(x2, 1053, 415, 128, 'MinIO', 'Фотографии товаров', 'normal', fs=27, ss=23)
    pair(x3, 617, 737, 'Создание\nплатежа', 'Ссылка,\nуведомление', 19, 21.5, 172, T)
    block(x3, 807, 415, 140, 'Внешний провайдер', 'YooKassa API', 'Приём платежей и выдача статуса', T, TL)
    d.arrow(x3, 989, x3, 877, c=T, sw=2.8)
    d.text(x3 + 16, 933, 'Оплата', 22, True, T, 'left')
    d.node(x3, 1053, 415, 128, 'Страница оплаты', 'Переход по ссылке из VK', 'teal', fs=27, ss=23)


architecture()


def nav():
    d = Diagram('03-Interface', 'Схема пользовательского интерфейса', 1660, 1050)
    d.node(590, 80, 400, 120, 'Меню покупателя', 'Сообщения сообщества VK', 'blue', fs=27, ss=23)
    x = 192
    u = 590
    v = 988
    d.arrow(590, 140, 590, 251)
    d.line([(498, 140), (498, 188), (x, 188), (x, 251)])
    d.line([(682, 140), (682, 188), (v, 188), (v, 251)])

    def pane(cx, y, t, sub, k='normal', h=128):
        d.node(cx, y, 344, h, t, sub, k, r=13, fs=25, ss=21.5)

    pane(x, 315, 'Каталог', 'Список брендов', 'blue')
    pane(x, 534, 'Выбор модели', 'Смартфоны\nвыбранного бренда')
    pane(x, 747, 'Карточка товара', 'Фото, цена, наличие\nи выбор количества', h=116)
    d.arrow(x, 379, x, 470)
    d.arrow(x, 598, x, 689)
    d.text(x + 13, 424, 'Выбрать бренд', 20.5, True, B, 'left')
    pane(u, 315, 'Корзина', 'Изменение количества\nи удаление позиций', 'blue')
    pane(u, 534, 'Подтверждение', 'Состав заказа\nи итоговая сумма')
    pane(u, 753, 'Оплата', 'Переход на страницу\nплатёжной системы', 'teal')
    d.arrow(u, 379, u, 470)
    d.text(u + 16, 423, 'Оформить', 21, True, B, 'left')
    d.arrow(u, 598, u, 689)
    d.text(u + 16, 643, 'Подтвердить', 21, True, B, 'left')
    d.line([(364, 838), (390, 838), (390, 315), (418, 315)], c=B)
    d.text(x + 13, 644, 'Выбрать', 20.5, True, B, 'left')
    d.box(x, 838, 344, 52, BL, B, 2.4, 10)
    d.text(x, 838, 'Добавить в корзину', 21.5, True, B)
    pane(v, 315, 'Мои заказы', 'История заказов\nпокупателя', 'blue')
    pane(v, 534, 'Карточка заказа', 'Номер, позиции,\nсумма и статус')
    d.arrow(v, 379, v, 470)
    d.text(v + 10, 423, 'Выбрать', 21, True, B, 'left')
    d.line([(v, 598), (v, 753), (762, 753)], c=T)
    d.text(v, 673, 'Повторить оплату,\nесли она доступна', 20.5, False, T, bg=W)
    d.node(590, 963, 528, 116, 'Результат оплаты', 'Сообщение со статусом заказа', 'teal', fs=25, ss=22)
    d.arrow(u, 817, u, 905, c=T)
    d.rule(1183, 24, 1183, 1024, GRID, 2.7)
    x = 1422
    d.node(x, 80, 428, 120, 'Меню администратора', 'Проверка прав по VK ID', 'blue', fs=27, ss=23)
    d.node(x, 315, 428, 128, 'Товары и архив', 'Список опубликованных\nи скрытых позиций', 'blue', fs=25, ss=22)
    d.arrow(x, 140, x, 251)
    d.node(x, 534, 428, 128, 'Добавление и правка', 'Бренд, название, цена,\nколичество на складе', fs=25, ss=22)
    d.arrow(x, 379, x, 470)
    d.text(x + 12, 423, 'Выбрать товар', 21, True, B, 'left')
    d.node(x, 753, 428, 128, 'Фотография товара', 'Прикрепить изображение\nв сообщении', fs=25, ss=22)
    d.arrow(x, 598, x, 689)
    d.node(x, 963, 428, 116, 'Управление публикацией', 'Опубликовать или скрыть', 'teal', fs=25, ss=22)
    d.arrow(x, 817, x, 905, c=T)


nav()


def mxfile(ds):
    mf = El('mxfile', host='app.diagrams.net', type='device', compressed='false')
    short = ['Логическая схема БД', 'Архитектура', 'Интерфейс']
    for d in ds:
        page = Sub(mf, 'diagram', name=d.key[:2] + '  ' + short[int(d.key[:2]) - 1], id='vk-' + d.key)
        graph = Sub(
            page,
            'mxGraphModel',
            dx=n(d.w),
            dy=n(d.h),
            grid='0',
            gridSize='10',
            guides='1',
            tooltips='1',
            connect='1',
            arrows='1',
            fold='1',
            page='1',
            pageScale='1',
            pageWidth=n(d.w),
            pageHeight=n(d.h),
            math='0',
            shadow='0',
            background=W,
        )
        root = Sub(graph, 'root')
        Sub(root, 'mxCell', id='0')
        Sub(root, 'mxCell', id='1', parent='0')
        nodes = {}

        def inshape(box, x, y, margin=0):
            a, b, w, h = box
            return a - margin <= x <= a + w + margin and b - margin <= y <= b + h + margin

        # Treat nodes and tables as parents of their editable labels.
        for i, o in enumerate(d.ops, 2):
            if o[0] == 'shape':
                _, typ, x, y, w, h, fill, stroke, sw, r = o
                if w < 115 or h < 60:
                    continue
                nodes[str(i)] = (x - w / 2, y - h / 2, w, h)

        def node_for(i, x, y, w, h, nodes=nodes):
            for j, box in nodes.items():
                if int(j) >= i:
                    continue
                a, b, u, v = box
                if inshape(box, x - w / 2, y - h / 2, 1.0) and inshape(box, x + w / 2, y + h / 2, 1.0):
                    return j, a, b
            return '1', 0, 0

        def geo(cell, x, y, w, h, idx):
            parent, dx, dy = node_for(idx, x, y, w, h)
            cell.set('parent', parent)
            Sub(
                cell,
                'mxGeometry',
                x=n(x - w / 2 - dx),
                y=n(y - h / 2 - dy),
                width=n(w),
                height=n(h),
                **{'as': 'geometry'},
            )

        for i, o in enumerate(d.ops, 2):
            style = ''
            if o[0] == 'shape':
                _, typ, x, y, w, h, fill, stroke, sw, r = o
                style = (
                    'shape='
                    + {'ellipse': 'ellipse', 'box': 'rectangle', 'rhombus': 'rhombus'}[typ]
                    + ';whiteSpace=wrap;html=0;fillColor='
                    + (fill or 'none')
                    + ';strokeColor='
                    + (stroke or 'none')
                    + ';strokeWidth='
                    + n(sw)
                    + ';'
                )
                if r:
                    style += 'rounded=1;absoluteArcSize=1;arcSize=' + n(r * 2) + ';'
                cell = Sub(root, 'mxCell', id=str(i), value='', vertex='1', style=style)
                geo(cell, x, y, w, h, i)
            elif o[0] == 'text':
                _, x, y, t, fs, b, c, width = o
                style = (
                    'text;html=0;strokeColor=none;fillColor=none;spacing=0;resizable=1;align=center;verticalAlign=middle;whiteSpace=nowrap;fontFamily=Arial;fontSize='
                    + n(fs)
                    + ';fontColor='
                    + c
                    + ';fontStyle='
                    + ('1' if b else '0')
                    + ';'
                )
                cell = Sub(root, 'mxCell', id=str(i), value=t, vertex='1', style=style)
                geo(cell, x, y, width + 5, fs * 1.14, i)
            else:
                _, pts, arrow, c, sw, sz, dash = o
                style = (
                    'edgeStyle=none;rounded=0;html=0;startArrow=none;endArrow='
                    + ('block' if arrow else 'none')
                    + ';endSize=9;endFill=1;strokeColor='
                    + c
                    + ';strokeWidth='
                    + n(sw)
                    + ';dashed='
                    + ('1' if dash else '0')
                    + ';'
                )
                parent = '1'
                dx = dy = 0
                if not arrow and len(pts) == 2:
                    (x, y), (xx, yy) = pts
                    parent, dx, dy = node_for(i, (x + xx) / 2, (y + yy) / 2, abs(x - xx), abs(y - yy))
                cell = Sub(root, 'mxCell', id=str(i), value='', edge='1', parent=parent)
                geom = Sub(cell, 'mxGeometry', relative='1', **{'as': 'geometry'})
                for term, (x, y), prefix in [('source', pts[0], 'exit'), ('target', pts[-1], 'entry')]:
                    attached = False
                    if parent == '1' and arrow:
                        for j, box in nodes.items():
                            a, b, w, h = box
                            if (
                                inshape(box, x, y, 0.1)
                                and min(abs(x - a), abs(x - (a + w)), abs(y - b), abs(y - (b + h))) < 0.1
                            ):
                                cell.set(term, j)
                                style += (
                                    prefix
                                    + 'X='
                                    + n((x - a) / w)
                                    + ';'
                                    + prefix
                                    + 'Y='
                                    + n((y - b) / h)
                                    + ';'
                                    + prefix
                                    + 'Perimeter=0;'
                                )
                                attached = True
                                break
                    if not attached:
                        Sub(geom, 'mxPoint', x=n(x - dx), y=n(y - dy), **{'as': term + 'Point'})
                if len(pts) > 2:
                    arr = Sub(geom, 'Array', **{'as': 'points'})
                    for x, y in pts[1:-1]:
                        Sub(arr, 'mxPoint', x=n(x - dx), y=n(y - dy))
                cell.set('style', style)
    path = out / 'RPZ-VK.drawio'
    et.ElementTree(mf).write(path, encoding='utf-8', xml_declaration=True)
    return path


fm.registerFont(TTFont('stamp', '/System/Library/Fonts/Supplemental/Arial Narrow Italic.ttf'))


def centered(c, x, y, width, txt, fs):
    c.setFont('stamp', min(fs, width / fm.stringWidth(txt, 'stamp', 1)))
    c.drawCentredString(x, y, txt)


mxfile(figs)
files = ['logical model', 'stack', 'interface']
for i, d in enumerate(figs, 1):
    d.svg()
    fn = files[i - 1] + '.pdf'
    blank = ZipFile(Path(__file__).with_name('Blank-A3.zip')).read(fn)
    w = PdfWriter(clone_from=PdfReader(BytesIO(blank)))
    p = w.pages[0]
    stream = p.get_contents().get_data()
    # Remove just the three original text operators: old code, counter and rotated code.
    for token in [rb'138\.898', rb'60\.2363', rb'814\.961']:
        stream, count = re.subn(rb'(' + token + rb' Tm\s*)\[.*?\]TJ', rb'\1', stream, count=1, flags=re.S)
        assert count == 1
    data = DecodedStreamObject()
    data.set_data(stream)
    p.replace_contents(data)
    page = BytesIO()
    cv = canvas.Canvas(page, pagesize=(1190.55, 841.89))
    code = f'К.П. 24КИ088-09.03.02.{i:02d}'
    centered(cv, 156, 801, 187, code, 19)
    centered(cv, 993, 141, 285, code, 27)
    centered(cv, 1062.7, 60.3, 50, f'Лист  {i}', 12.5)
    centered(cv, 1133.8, 60.3, 76, 'Листов  3', 12.5)
    scale = min(1085 / d.w, 592 / d.h)
    d.pdf(cv, scale, 616.54 - d.w * scale / 2, 479.06 - d.h * scale / 2)
    cv.showPage()
    cv.save()
    p.merge_page(PdfReader(page).pages[0])
    p.compress_content_streams()
    w.add_metadata({'/Title': d.name, '/Author': 'Голованов А. А.', '/Subject': code})
    w.write(out / fn)
    text = PdfReader(out / fn).pages[0].extract_text()
    assert text.count(code) == 2 and f'Лист  {i}' in text and 'Листов  3' in text
    print(fn, code, d.notes)
    individual = canvas.Canvas(str(wk / (d.key + '.pdf')), pagesize=(d.w, d.h))
    d.pdf(individual)
    individual.showPage()
    individual.save()
    subprocess.run(
        ['pdftoppm', '-png', '-scale-to', '2100', '-singlefile', str(wk / (d.key + '.pdf')), str(wk / d.key)],
        check=True,
    )
