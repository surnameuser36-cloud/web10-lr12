import hashlib
import os
import random
import re
import secrets
from datetime import date

from flask import Flask, render_template, session
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import IntegerField, SelectField, StringField, SubmitField
from wtforms.validators import InputRequired, Length, NumberRange, Optional

from image_processing import (
    MAX_WATERMARK_PIXELS,
    ImageInputError,
    apply_watermark,
    color_histograms,
    draw_cross_on_image,
    histogram_url,
    image_url,
    make_image_stamp,
    make_text_stamp,
    read_image,
)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
VERIFY_TOKEN = 'TUSUR-CHERENKOV-20261225-0A2FA88B'

CROSS_TYPES = {"vertical": "Вертикальный крест", "horizontal": "Горизонтальный крест"}
COLOR_NAMES = {
    "red": "Красный",
    "green": "Зелёный",
    "blue": "Синий",
    "black": "Чёрный",
    "white": "Белый",
    "yellow": "Жёлтый",
    "purple": "Фиолетовый",
}
WATERMARK_TYPES = {"none": "Без знака", "text": "Текст", "image": "Изображение"}
POSITIONS = {
    "top-left": "Сверху слева",
    "top-right": "Сверху справа",
    "center": "По центру",
    "bottom-left": "Снизу слева",
    "bottom-right": "Снизу справа",
}


class ImageCrossForm(FlaskForm):
    image = FileField("Исходное изображение", validators=[
        FileRequired(message="Выберите изображение"),
        FileAllowed(["jpg", "jpeg", "png"], "Допустимы только JPEG и PNG"),
    ])
    cross_type = SelectField("Тип креста", choices=list(CROSS_TYPES.items()), default="vertical")
    cross_color = SelectField("Цвет креста", choices=list(COLOR_NAMES.items()), default="red")
    watermark = SelectField("Водяной знак", choices=list(WATERMARK_TYPES.items()), default="none")
    watermark_text = StringField("Текст знака", validators=[
        Optional(), Length(max=60, message="Не более 60 символов"),
    ])
    watermark_image = FileField("Файл знака", validators=[
        FileAllowed(["jpg", "jpeg", "png"], "Допустимы только JPEG и PNG"),
    ])
    position = SelectField("Положение знака", choices=list(POSITIONS.items()), default="bottom-right")
    opacity = IntegerField("Непрозрачность знака, %", default=60, validators=[
        Optional(), NumberRange(min=0, max=100, message="Укажите число от 0 до 100"),
    ])
    captcha_answer = IntegerField("Ответ на задачу", validators=[InputRequired(message="Введите ответ")])
    submit = SubmitField("Обработать изображение")


def refresh_captcha():
    operator = random.choice(("+", "-", "*"))
    if operator == "*":
        a, b = random.randint(2, 10), random.randint(2, 10)
        answer = a * b
    elif operator == "-":
        a = random.randint(10, 50)
        b = random.randint(1, a)
        answer = a - b
    else:
        a, b = random.randint(10, 50), random.randint(10, 50)
        answer = a + b
    session["captcha_question"] = f"{a} {operator} {b} = ?"
    session["captcha_answer"] = answer


def watermark_from_form(form, image):
    if form.watermark.data == "text":
        text = (form.watermark_text.data or "").strip()
        if not text:
            raise ImageInputError("Введите текст водяного знака.")
        return make_text_stamp(text, image.size)
    if form.watermark.data == "image":
        if not form.watermark_image.data:
            raise ImageInputError("Загрузите изображение водяного знака.")
        icon = read_image(form.watermark_image.data.stream, "Водяной знак", MAX_WATERMARK_PIXELS, "RGBA")
        return make_image_stamp(icon, image.size)
    return None


def render_page(form, status=200, **details):
    return render_template("index.html", form=form,
                           captcha_question=session["captcha_question"], **details), status


@app.errorhandler(413)
def request_too_large(_error):
    refresh_captcha()
    return render_page(ImageCrossForm(formdata=None), 413,
                       processing_error="Размер запроса не должен превышать 16 МиБ.")


@app.route("/", methods=["GET", "POST"])
def index():
    if "captcha_answer" not in session:
        refresh_captcha()
    form = ImageCrossForm()
    if not form.validate_on_submit():
        return render_page(form)

    answer_is_correct = form.captcha_answer.data == session.get("captcha_answer")
    refresh_captcha()
    form.captcha_answer.data = None
    if not answer_is_correct:
        return render_page(form, 400, captcha_error="Неверный ответ. Решите новую задачу.")

    try:
        original = read_image(form.image.data.stream, "Исходное изображение")
        stamp = watermark_from_form(form, original)
        result = draw_cross_on_image(original, form.cross_type.data, form.cross_color.data)
        opacity = form.opacity.data if form.opacity.data is not None else 60
        if stamp is not None:
            result = apply_watermark(result, stamp, form.position.data, opacity)
    except ImageInputError as error:
        return render_page(form, 400, processing_error=str(error))
    except (OSError, ValueError, MemoryError):
        app.logger.exception("Ошибка обработки изображения")
        return render_page(form, 500, processing_error="Не удалось обработать изображение.")

    try:
        original_png = image_url(original)
        result_png = image_url(result)
    except (OSError, ValueError, RuntimeError, MemoryError):
        app.logger.exception("Ошибка сохранения PNG в памяти")
        return render_page(form, 500, processing_error="Не удалось подготовить изображение PNG.")

    try:
        before = color_histograms(original)
        after = color_histograms(result)
        ymax = 1.05 * max(values.max() for values in before + after)
        plot_original = histogram_url(before, "Исходное изображение", ymax)
        plot_result = histogram_url(after, "Обработанное изображение", ymax)
    except (OSError, ValueError, RuntimeError, MemoryError):
        app.logger.exception("Ошибка построения гистограмм")
        return render_page(form, 500, processing_error="Не удалось построить графики распределения.")

    return render_page(
        form, original_image=original_png, result_image=result_png,
        plot_original=plot_original, plot_result=plot_result,
        cross_type_text=CROSS_TYPES[form.cross_type.data],
        cross_color_text=COLOR_NAMES[form.cross_color.data],
        watermark_label=WATERMARK_TYPES[form.watermark.data],
        watermark_position=POSITIONS[form.position.data],
        watermark_opacity=opacity,
    )


def normalize_html(html):
    lines = (line.strip() for line in html.split("\n"))
    return "\n".join(re.sub(r"\s+", " ", line) for line in lines if line)


@app.get("/verify")
def verify():
    rendered_html = render_template("verify.html", token=VERIFY_TOKEN, today=date.today().isoformat())
    normalized_html = normalize_html(rendered_html)
    response = app.response_class(normalized_html, content_type="text/html; charset=utf-8")
    response.headers["X-Verify-Hash"] = hashlib.sha256(response.get_data()).hexdigest()
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
