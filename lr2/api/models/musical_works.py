"""Маршруты каталога музыкальных произведений."""

from flask_restx import Namespace, Resource, fields
from data.data import musical_works_data

api = Namespace("musical_works_catalog", description="Каталог музыкальных произведений")

# Описание объекта используется для автоматической документации Swagger.
WORK_FIELDS = {
    "id": fields.Integer(required=True, description="Идентификатор произведения"),
    "title": fields.String(required=True, description="Название произведения"),
    "artist": fields.String(required=True, description="Исполнитель или музыкальный коллектив"),
    "composer": fields.String(description="Композитор"),
    "genre": fields.String(required=True, description="Музыкальный жанр"),
    "album": fields.String(description="Альбом"),
    "release_year": fields.Integer(description="Год выпуска / запланированного выпуска"),
    "duration_seconds": fields.Integer(description="Длительность, секунд"),
    "bpm": fields.Integer(description="Темп в ударах в минуту"),
    "listens_count": fields.Integer(description="Количество прослушиваний"),
    "downloads_count": fields.Integer(description="Количество платных загрузок"),
    "price": fields.Float(description="Стоимость загрузки, руб."),
    "rating": fields.Float(description="Оценка от 0 до 5"),
    "language": fields.String(description="Язык исполнения"),
    "label": fields.String(description="Музыкальный лейбл"),
    "country": fields.String(description="Страна исполнителя"),
    "is_released": fields.Boolean(description="Произведение опубликовано"),
    "is_instrumental": fields.Boolean(description="Инструментальное произведение"),
    "description": fields.String(description="Описание произведения"),
}

WORK_MODEL = api.model("MusicalWork", WORK_FIELDS)
CREATE_MODEL = api.model("MusicalWorkCreate", {k: v for k, v in WORK_FIELDS.items() if k != "id"})

EDIT_LISTENS_MODEL = api.model("MusicalWorkListensEdit", {
    "id": fields.Integer(required=True),
    "listens_count": fields.Integer(required=True, description="Новое количество прослушиваний"),
})
EDIT_DOWNLOADS_MODEL = api.model("MusicalWorkDownloadsEdit", {
    "id": fields.Integer(required=True),
    "downloads_count": fields.Integer(required=True, description="Новое количество платных загрузок"),
})
EDIT_PRICE_MODEL = api.model("MusicalWorkPriceEdit", {
    "id": fields.Integer(required=True),
    "price": fields.Float(required=True, description="Новая цена, руб."),
})
EDIT_RATING_MODEL = api.model("MusicalWorkRatingEdit", {
    "id": fields.Integer(required=True),
    "rating": fields.Float(required=True, description="Новая оценка от 0 до 5"),
})
EDIT_STATUS_MODEL = api.model("MusicalWorkReleaseEdit", {
    "id": fields.Integer(required=True),
    "is_released": fields.Boolean(required=True, description="Статус публикации"),
    "release_year": fields.Integer(description="Год выпуска"),
})
EDIT_DETAILS_MODEL = api.model("MusicalWorkDetailsEdit", {
    "id": fields.Integer(required=True),
    "title": fields.String(required=True),
    "artist": fields.String(required=True),
    "composer": fields.String(required=True),
    "album": fields.String(required=True),
})

ALL_FIELDS = tuple(WORK_FIELDS)
TEXT_FIELDS = ("title", "artist", "composer", "genre", "album", "language", "label", "country")
NON_NEGATIVE_INTEGERS = ("listens_count", "downloads_count")
POSITIVE_INTEGERS = ("duration_seconds", "bpm")

DEFAULT_VALUES = {
    "composer": "Не указан",
    "album": "Сингл",
    "release_year": 2026,
    "duration_seconds": 180,
    "bpm": 100,
    "listens_count": 0,
    "downloads_count": 0,
    "price": 0.0,
    "rating": 0.0,
    "language": "Без слов",
    "label": "Не указан",
    "country": "Не указана",
    "is_released": False,
    "is_instrumental": False,
    "description": "",
}


def find_work(work_id):
    """Находит произведение по идентификатору или возвращает None."""
    return next((work for work in musical_works_data if work["id"] == work_id), None)


def next_id():
    """Возвращает следующий свободный идентификатор."""
    return max((work["id"] for work in musical_works_data), default=0) + 1


def validate_work(data):
    """Проверяет поля объекта перед сохранением."""
    for key in ("title", "artist", "genre"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            api.abort(400, f"Поле '{key}' должно быть непустой строкой")
    for key in TEXT_FIELDS:
        if key in data and not isinstance(data[key], str):
            api.abort(400, f"Поле '{key}' должно быть строкой")
    for key in NON_NEGATIVE_INTEGERS:
        if not isinstance(data.get(key), int) or isinstance(data[key], bool) or data[key] < 0:
            api.abort(400, f"Поле '{key}' должно быть целым неотрицательным числом")
    for key in POSITIVE_INTEGERS:
        if not isinstance(data.get(key), int) or isinstance(data[key], bool) or data[key] <= 0:
            api.abort(400, f"Поле '{key}' должно быть положительным целым числом")
    year = data.get("release_year")
    if not isinstance(year, int) or isinstance(year, bool) or not 1900 <= year <= 2100:
        api.abort(400, "Год выпуска должен быть от 1900 до 2100")
    for key in ("price", "rating"):
        value = data.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            api.abort(400, f"Поле '{key}' должно быть числом")
    if data["price"] < 0 or not 0 <= data["rating"] <= 5:
        api.abort(400, "Цена не может быть отрицательной, рейтинг должен быть от 0 до 5")
    for key in ("is_released", "is_instrumental"):
        if not isinstance(data.get(key), bool):
            api.abort(400, f"Поле '{key}' должно иметь логическое значение")
    if not isinstance(data.get("description"), str):
        api.abort(400, "Описание должно быть строкой")


def edit_existing(payload, updates):
    """Применяет указанные изменения к существующему произведению."""
    work = find_work(payload["id"])
    if work is None:
        api.abort(404, "Произведение с таким ID не найдено")
    updated = {**work, **{key: payload[key] for key in updates if key in payload}}
    validate_work(updated)
    work.update(updated)
    return work


def filter_works(field, term):
    """Выбирает записи, в которых встречается заданный текст."""
    return [work for work in musical_works_data if term.casefold() in work[field].casefold()]


@api.route("/list/all")
class ListAllWorks(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def get(self):
        """Получить все музыкальные произведения"""
        return musical_works_data


@api.route("/list/all/sortBy/<string:field_name>")
class SortWorks(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def get(self, field_name):
        """Отсортировать музыкальные произведения по выбранному полю"""
        if field_name not in ALL_FIELDS:
            api.abort(400, f"Поле '{field_name}' не поддерживается")
        return sorted(musical_works_data, key=lambda item: (item.get(field_name) is None, item.get(field_name)))


@api.route("/work/getBy/id/<int:work_id>")
class WorkById(Resource):
    @api.marshal_with(WORK_MODEL, envelope="work")
    def get(self, work_id):
        """Найти музыкальное произведение по ID"""
        work = find_work(work_id)
        if work is None:
            api.abort(404, "Произведение с таким ID не найдено")
        return work


@api.route("/work/deleteBy/id/<int:work_id>")
class WorkDeleteById(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def delete(self, work_id):
        """Удалить произведение по ID"""
        work = find_work(work_id)
        if work is None:
            api.abort(404, "Произведение с таким ID не найдено")
        musical_works_data.remove(work)
        return musical_works_data


@api.route("/work/deleteBy/title/<string:title>")
class WorkDeleteByTitle(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def delete(self, title):
        """Удалить все произведения с точным названием"""
        found = [work for work in musical_works_data if work["title"].casefold() == title.casefold()]
        if not found:
            api.abort(404, "Произведения с таким названием не найдены")
        for work in found:
            musical_works_data.remove(work)
        return musical_works_data


@api.route("/work/deleteBy/artist/<string:artist>")
class WorkDeleteByArtist(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def delete(self, artist):
        """Удалить все произведения указанного исполнителя"""
        found = [work for work in musical_works_data if work["artist"].casefold() == artist.casefold()]
        if not found:
            api.abort(404, "Произведения указанного исполнителя не найдены")
        for work in found:
            musical_works_data.remove(work)
        return musical_works_data


@api.route("/work/add")
class WorkAdd(Resource):
    @api.expect(CREATE_MODEL, validate=True)
    @api.marshal_with(WORK_MODEL, envelope="work", code=201)
    def post(self):
        """Добавить новое музыкальное произведение"""
        payload = dict(api.payload or {})
        work = {**DEFAULT_VALUES, **{k: v for k, v in payload.items() if k in ALL_FIELDS and k != "id"}}
        work["id"] = next_id()
        validate_work(work)
        musical_works_data.append(work)
        return work, 201


@api.route("/work/update")
class WorkUpdate(Resource):
    @api.expect(WORK_MODEL, validate=True)
    @api.marshal_with(WORK_MODEL, envelope="work")
    def put(self):
        """Полностью обновить музыкальное произведение"""
        payload = dict(api.payload or {})
        work = find_work(payload["id"])
        if work is None:
            api.abort(404, "Произведение с таким ID не найдено")
        updated = {**DEFAULT_VALUES, **{k: v for k, v in payload.items() if k in ALL_FIELDS}}
        updated["id"] = work["id"]
        validate_work(updated)
        work.clear()
        work.update(updated)
        return work


@api.route("/work/editBy/id/listens")
class WorkEditListens(Resource):
    @api.expect(EDIT_LISTENS_MODEL, validate=True)
    @api.marshal_with(WORK_MODEL, envelope="work")
    def patch(self):
        """Изменить количество прослушиваний"""
        return edit_existing(api.payload, ("listens_count",))


@api.route("/work/editBy/id/downloads")
class WorkEditDownloads(Resource):
    @api.expect(EDIT_DOWNLOADS_MODEL, validate=True)
    @api.marshal_with(WORK_MODEL, envelope="work")
    def patch(self):
        """Изменить количество платных загрузок"""
        return edit_existing(api.payload, ("downloads_count",))


@api.route("/work/editBy/id/price")
class WorkEditPrice(Resource):
    @api.expect(EDIT_PRICE_MODEL, validate=True)
    @api.marshal_with(WORK_MODEL, envelope="work")
    def patch(self):
        """Изменить стоимость произведения"""
        return edit_existing(api.payload, ("price",))


@api.route("/work/editBy/id/rating")
class WorkEditRating(Resource):
    @api.expect(EDIT_RATING_MODEL, validate=True)
    @api.marshal_with(WORK_MODEL, envelope="work")
    def patch(self):
        """Изменить оценку произведения"""
        return edit_existing(api.payload, ("rating",))


@api.route("/work/editBy/id/status")
class WorkEditStatus(Resource):
    @api.expect(EDIT_STATUS_MODEL, validate=True)
    @api.marshal_with(WORK_MODEL, envelope="work")
    def patch(self):
        """Изменить статус публикации и при необходимости год выпуска"""
        return edit_existing(api.payload, ("is_released", "release_year"))


@api.route("/work/editBy/id/details")
class WorkEditDetails(Resource):
    @api.expect(EDIT_DETAILS_MODEL, validate=True)
    @api.marshal_with(WORK_MODEL, envelope="work")
    def put(self):
        """Обновить название, исполнителя, композитора и альбом"""
        return edit_existing(api.payload, ("title", "artist", "composer", "album"))


@api.route("/list/artist/<string:artist>")
class ListByArtist(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def get(self, artist):
        """Список произведений исполнителя"""
        return filter_works("artist", artist)


@api.route("/list/composer/<string:composer>")
class ListByComposer(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def get(self, composer):
        """Список произведений композитора"""
        return filter_works("composer", composer)


@api.route("/list/genre/<string:genre>")
class ListByGenre(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def get(self, genre):
        """Список произведений определённого жанра"""
        return filter_works("genre", genre)


@api.route("/list/album/<string:album>")
class ListByAlbum(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def get(self, album):
        """Список произведений из определённого альбома"""
        return filter_works("album", album)


@api.route("/list/language/<string:language>")
class ListByLanguage(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def get(self, language):
        """Список произведений на заданном языке"""
        return filter_works("language", language)


@api.route("/list/country/<string:country>")
class ListByCountry(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def get(self, country):
        """Список произведений по стране исполнителя"""
        return filter_works("country", country)


@api.route("/list/released")
class ListReleased(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def get(self):
        """Опубликованные произведения"""
        return [work for work in musical_works_data if work["is_released"]]


@api.route("/list/upcoming")
class ListUpcoming(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def get(self):
        """Запланированные к выпуску произведения"""
        return [work for work in musical_works_data if not work["is_released"]]


@api.route("/list/instrumental")
class ListInstrumental(Resource):
    @api.marshal_list_with(WORK_MODEL, envelope="works")
    def get(self):
        """Инструментальные произведения"""
        return [work for work in musical_works_data if work["is_instrumental"]]
