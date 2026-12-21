"""Статистика музыкальных произведений (NumPy)."""

from collections import defaultdict
import numpy as np
from flask_restx import Namespace, Resource, fields
from data.data import musical_works_data

api = Namespace("musical_works_statistics", description="Статистика по музыкальным произведениям")

STATISTIC_MODEL = api.model("MusicalWorkStatistic", {
    "min": fields.Float(description="Минимальное значение"),
    "max": fields.Float(description="Максимальное значение"),
    "mean": fields.Float(description="Среднее значение"),
    "median": fields.Float(description="Медиана"),
    "std_dev": fields.Float(description="Стандартное отклонение"),
    "count": fields.Integer(description="Количество произведений"),
})

NUMERIC_FIELDS = (
    "release_year", "duration_seconds", "bpm", "listens_count",
    "downloads_count", "price", "rating", "estimated_revenue",
)


def numeric_value(work, field):
    """Получает числовой показатель, включая расчётную выручку от загрузок."""
    if field == "estimated_revenue":
        return work["downloads_count"] * work["price"]
    return work.get(field)


def numbers_statistics(values):
    """Возвращает описательную статистику набора чисел."""
    arr = np.asarray(values, dtype=np.float64)
    return {
        "min": float(np.min(arr)),
        "max": float(np.max(arr)),
        "mean": float(np.mean(arr)),
        "median": float(np.median(arr)),
        "std_dev": float(np.std(arr)),
        "count": len(arr),
    }


def calculate_statistics(field):
    """Вычисляет статистику по одному числовому показателю."""
    values = [numeric_value(work, field) for work in musical_works_data]
    values = [value for value in values if value is not None]
    if not values:
        api.abort(404, "В каталоге пока нет данных для статистики")
    return numbers_statistics(values)


def create_stat_route(field_name):
    """Регистрирует GET-маршрут для заданного числового поля."""
    class StatOfField(Resource):
        @api.marshal_with(STATISTIC_MODEL, envelope="statistics")
        def get(self):
            """Получить статистические характеристики выбранного показателя"""
            return calculate_statistics(field_name)

    StatOfField.__name__ = f"StatOf_{field_name}"
    StatOfField.__qualname__ = f"StatOf_{field_name}"
    api.add_resource(StatOfField, f"/of/{field_name}")


for _field in NUMERIC_FIELDS:
    create_stat_route(_field)


def group_count(field):
    """Подсчитывает произведения в каждой категории."""
    result = {}
    for work in musical_works_data:
        name = work[field]
        result[name] = result.get(name, 0) + 1
    return result


def group_sum(group_field, value_field):
    """Суммирует числовые значения по категориям."""
    result = defaultdict(float)
    for work in musical_works_data:
        result[work[group_field]] += numeric_value(work, value_field)
    return {key: round(value, 2) for key, value in result.items()}


def group_descriptive(group_field, numeric_field):
    """Возвращает min/max/среднее по числовому показателю в каждой категории."""
    grouped = defaultdict(list)
    for work in musical_works_data:
        grouped[work[group_field]].append(numeric_value(work, numeric_field))
    return {group: numbers_statistics(values) for group, values in grouped.items()}


@api.route("/by/genre")
class StatisticByGenre(Resource):
    def get(self):
        """Количество произведений по жанрам"""
        return {"genres": group_count("genre"), "total": len(musical_works_data)}


@api.route("/by/artist")
class StatisticByArtist(Resource):
    def get(self):
        """Количество произведений по исполнителям"""
        return {"artists": group_count("artist"), "total": len(musical_works_data)}


@api.route("/by/composer")
class StatisticByComposer(Resource):
    def get(self):
        """Количество произведений по композиторам"""
        return {"composers": group_count("composer"), "total": len(musical_works_data)}


@api.route("/by/language")
class StatisticByLanguage(Resource):
    def get(self):
        """Распределение произведений по языкам"""
        return {"languages": group_count("language"), "total": len(musical_works_data)}


@api.route("/by/country")
class StatisticByCountry(Resource):
    def get(self):
        """Распределение произведений по странам"""
        return {"countries": group_count("country"), "total": len(musical_works_data)}


@api.route("/by/label")
class StatisticByLabel(Resource):
    def get(self):
        """Распределение произведений по лейблам"""
        return {"labels": group_count("label"), "total": len(musical_works_data)}


@api.route("/listens/by/artist")
class ListensByArtist(Resource):
    def get(self):
        """Суммарные прослушивания по исполнителям"""
        return {"listens_by_artist": group_sum("artist", "listens_count")}


@api.route("/listens/by/genre")
class ListensByGenre(Resource):
    def get(self):
        """Суммарные прослушивания по жанрам"""
        return {"listens_by_genre": group_sum("genre", "listens_count")}


@api.route("/downloads/by/album")
class DownloadsByAlbum(Resource):
    def get(self):
        """Суммарные платные загрузки по альбомам"""
        return {"downloads_by_album": group_sum("album", "downloads_count")}


@api.route("/duration/by/genre")
class DurationByGenre(Resource):
    def get(self):
        """Статистика длительности композиций по жанрам"""
        return {"duration_by_genre": group_descriptive("genre", "duration_seconds")}


@api.route("/rating/by/artist")
class RatingByArtist(Resource):
    def get(self):
        """Статистика оценок произведений по исполнителям"""
        return {"rating_by_artist": group_descriptive("artist", "rating")}


@api.route("/price/by/genre")
class PriceByGenre(Resource):
    def get(self):
        """Статистика стоимости музыкальных произведений по жанрам"""
        return {"price_by_genre": group_descriptive("genre", "price")}


@api.route("/released/summary")
class ReleasedSummary(Resource):
    def get(self):
        """Количество выпущенных и запланированных произведений"""
        released = sum(work["is_released"] for work in musical_works_data)
        return {
            "released": released,
            "upcoming": len(musical_works_data) - released,
            "total": len(musical_works_data),
        }


@api.route("/instrumental/summary")
class InstrumentalSummary(Resource):
    def get(self):
        """Количество инструментальных и вокальных произведений"""
        instrumental = sum(work["is_instrumental"] for work in musical_works_data)
        return {
            "instrumental": instrumental,
            "vocal": len(musical_works_data) - instrumental,
            "total": len(musical_works_data),
        }


@api.route("/revenue_potential/by/work")
class RevenuePotentialByWork(Resource):
    def get(self):
        """Расчётная валовая выручка от загрузок (загрузки × цена)"""
        return {"works": [
            {
                "id": work["id"],
                "title": work["title"],
                "artist": work["artist"],
                "estimated_revenue": round(numeric_value(work, "estimated_revenue"), 2),
            }
            for work in musical_works_data
        ]}


@api.route("/summary/by/work")
class SummaryByWork(Resource):
    def get(self):
        """Сводные показатели для каждого музыкального произведения"""
        return {"works": [
            {
                "id": work["id"],
                "title": work["title"],
                "artist": work["artist"],
                "duration_seconds": work["duration_seconds"],
                "listens_count": work["listens_count"],
                "downloads_count": work["downloads_count"],
                "rating": work["rating"],
            }
            for work in musical_works_data
        ]}
