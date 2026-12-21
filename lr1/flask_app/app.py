from flask import Flask, make_response, render_template, session, url_for
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import IntegerField, SelectField, SubmitField
from wtforms.validators import DataRequired, InputRequired
from werkzeug.utils import secure_filename
from PIL import Image, ImageDraw
import hashlib
import os
import random
import re
import secrets
import uuid
from datetime import date

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


app = Flask(__name__)
VERIFY_TOKEN = 'TUSUR-CHERENKOV-20261108-1087F48E'
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["UPLOAD_FOLDER"] = os.path.join(app.static_folder, "images")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

CROSS_COLORS = {
    "red": (255, 0, 0),
    "green": (0, 170, 0),
    "blue": (0, 0, 255),
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "yellow": (255, 215, 0),
    "purple": (128, 0, 128),
}


def generate_captcha():
    """Генерирует простую математическую CAPTCHA."""
    operations = [
        ("+", lambda a, b: a + b),
        ("-", lambda a, b: a - b),
        ("*", lambda a, b: a * b),
    ]
    op_symbol, op_func = random.choice(operations)

    if op_symbol == "*":
        a = random.randint(2, 10)
        b = random.randint(2, 10)
    elif op_symbol == "-":
        a = random.randint(10, 50)
        b = random.randint(1, a)
    else:
        a = random.randint(10, 50)
        b = random.randint(10, 50)

    return f"{a} {op_symbol} {b} = ?", op_func(a, b)


class ImageCrossForm(FlaskForm):
    image = FileField(
        "Изображение",
        validators=[
            FileRequired(message="Выберите изображение"),
            FileAllowed(["jpg", "jpeg", "png"], "Разрешены только jpg, jpeg и png"),
        ],
    )
    cross_type = SelectField(
        "Тип креста",
        choices=[
            ("vertical", "Вертикальный крест"),
            ("horizontal", "Горизонтальный крест"),
        ],
        default="vertical",
        validators=[DataRequired(message="Выберите тип креста")],
    )
    cross_color = SelectField(
        "Цвет креста",
        choices=[
            ("red", "Красный"),
            ("green", "Зелёный"),
            ("blue", "Синий"),
            ("black", "Чёрный"),
            ("white", "Белый"),
            ("yellow", "Жёлтый"),
            ("purple", "Фиолетовый"),
        ],
        default="red",
        validators=[DataRequired(message="Выберите цвет креста")],
    )
    captcha_answer = IntegerField(
        "Ответ на задачу",
        validators=[InputRequired(message="Введите ответ на задачу")],
    )
    submit = SubmitField("Нарисовать крест")



def draw_cross_on_image(image_path, cross_type, color_name):
    """Рисует на изображении вертикальный или горизонтальный крест заданного цвета."""
    original_img = Image.open(image_path).convert("RGB")
    result_img = original_img.copy()

    width, height = result_img.size
    draw = ImageDraw.Draw(result_img)
    color = CROSS_COLORS.get(color_name, (255, 0, 0))

    center_x = width // 2
    center_y = height // 2
    base_size = min(width, height)
    main_thickness = max(3, base_size // 10)
    secondary_thickness = max(3, main_thickness // 2)
    short_half_length = max(10, base_size // 4)

    if cross_type == "vertical":
        draw.rectangle(
            [
                center_x - main_thickness // 2,
                0,
                center_x + main_thickness // 2,
                height - 1,
            ],
            fill=color,
        )
        draw.rectangle(
            [
                max(0, center_x - short_half_length),
                center_y - secondary_thickness // 2,
                min(width - 1, center_x + short_half_length),
                center_y + secondary_thickness // 2,
            ],
            fill=color,
        )
    else:
        draw.rectangle(
            [
                0,
                center_y - main_thickness // 2,
                width - 1,
                center_y + main_thickness // 2,
            ],
            fill=color,
        )
        draw.rectangle(
            [
                center_x - secondary_thickness // 2,
                max(0, center_y - short_half_length),
                center_x + secondary_thickness // 2,
                min(height - 1, center_y + short_half_length),
            ],
            fill=color,
        )

    return original_img, result_img



def plot_color_distribution(image, title, filename):
    """Строит RGB-гистограмму распределения цветов изображения."""
    img_array = np.array(image.convert("RGB"))

    red = img_array[:, :, 0].ravel()
    green = img_array[:, :, 1].ravel()
    blue = img_array[:, :, 2].ravel()

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.hist(red, bins=256, range=(0, 255), color="red", alpha=0.45, label="R")
    ax.hist(green, bins=256, range=(0, 255), color="green", alpha=0.45, label="G")
    ax.hist(blue, bins=256, range=(0, 255), color="blue", alpha=0.45, label="B")
    ax.set_title(title)
    ax.set_xlabel("Интенсивность пикселя")
    ax.set_ylabel("Количество пикселей")
    ax.legend()
    ax.grid(True, alpha=0.25)
    fig.tight_layout()

    plot_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    fig.savefig(plot_path, dpi=100)
    plt.close(fig)

    return plot_path



def clear_old_files():
    """Удаляет старые изображения и графики из папки static/images."""
    folder = app.config["UPLOAD_FOLDER"]

    for filename in os.listdir(folder):
        if filename.startswith(("uploaded_", "result_", "plot_", "stripes_", "noisy_")):
            try:
                os.remove(os.path.join(folder, filename))
            except OSError:
                pass


@app.route("/", methods=["GET", "POST"])
def index():
    form = ImageCrossForm()

    if "captcha_answer" not in session:
        question, answer = generate_captcha()
        session["captcha_question"] = question
        session["captcha_answer"] = answer

    captcha_question = session.get("captcha_question", "")
    captcha_error = None

    if form.validate_on_submit():
        user_answer = form.captcha_answer.data
        correct_answer = session.get("captcha_answer")

        if user_answer != correct_answer:
            captcha_error = "Неверный ответ на задачу. Попробуйте ещё раз."
            question, answer = generate_captcha()
            session["captcha_question"] = question
            session["captcha_answer"] = answer

            return render_template(
                "index.html",
                form=form,
                captcha_question=question,
                captcha_error=captcha_error,
            )

        clear_old_files()

        file = form.image.data
        safe_name = secure_filename(file.filename)
        unique_part = uuid.uuid4().hex[:8]
        original_filename = f"uploaded_{unique_part}_{safe_name}"
        original_path = os.path.join(app.config["UPLOAD_FOLDER"], original_filename)
        file.save(original_path)

        cross_type = form.cross_type.data
        cross_color = form.cross_color.data
        original_img, result_img = draw_cross_on_image(original_path, cross_type, cross_color)

        result_filename = f"result_{unique_part}.png"
        result_path = os.path.join(app.config["UPLOAD_FOLDER"], result_filename)
        result_img.save(result_path)

        plot_original = plot_color_distribution(
            original_img,
            "Распределение цветов исходного изображения",
            f"plot_original_{unique_part}.png",
        )
        plot_result = plot_color_distribution(
            result_img,
            "Распределение цветов нового изображения",
            f"plot_result_{unique_part}.png",
        )

        question, answer = generate_captcha()
        session["captcha_question"] = question
        session["captcha_answer"] = answer

        cross_type_text = "вертикальный" if cross_type == "vertical" else "горизонтальный"
        color_text_map = {
            "red": "красный",
            "green": "зелёный",
            "blue": "синий",
            "black": "чёрный",
            "white": "белый",
            "yellow": "жёлтый",
            "purple": "фиолетовый",
        }
        cross_color_text = color_text_map.get(cross_color, cross_color)

        return render_template(
            "index.html",
            form=form,
            original_image=url_for("static", filename=f"images/{original_filename}"),
            result_image=url_for("static", filename=f"images/{result_filename}"),
            plot_original=url_for("static", filename="images/" + os.path.basename(plot_original)),
            plot_result=url_for("static", filename="images/" + os.path.basename(plot_result)),
            cross_type=cross_type,
            cross_type_text=cross_type_text,
            cross_color=cross_color,
            cross_color_text=cross_color_text,
            captcha_question=question,
            captcha_error=captcha_error,
        )

    return render_template(
        "index.html",
        form=form,
        captcha_question=captcha_question,
        captcha_error=captcha_error,
    )


def normalize_html(html):
    lines = (line.strip() for line in html.split("\n"))
    return "\n".join(re.sub(r"\s+", " ", line) for line in lines if line)


@app.get("/verify")
def verify():
    today = date.today().isoformat()
    html = render_template("verify.html", token=VERIFY_TOKEN, today=today)
    normalized = normalize_html(html)
    response = make_response(html)
    response.headers["X-Verify-Hash"] = hashlib.sha256(
        normalized.encode("utf-8")
    ).hexdigest()
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
