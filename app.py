import json
import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, url_for
from openai import OpenAI

BASE_DIR = Path(__file__).parent
ENV_FILE = BASE_DIR / ".env"
DATA_FILE = BASE_DIR / "data" / "products.json"

load_dotenv(ENV_FILE)

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")

class ProductDataError(Exception):
    pass

def refresh_environment():
    load_dotenv(ENV_FILE, override=True)

def is_openai_configured():
    refresh_environment()
    return bool(os.getenv("OPENAI_API_KEY"))

def load_products():
    if not DATA_FILE.exists():
        raise ProductDataError("Product data file is missing: data/products.json")

    try:
        with DATA_FILE.open("r", encoding="utf-8") as file:
            products = json.load(file)
    except json.JSONDecodeError:
        raise ProductDataError("Product data file is invalid JSON.")

    if not isinstance(products, list):
        raise ProductDataError("Product data must be a JSON array.")

    return products

def save_products(products):
    DATA_FILE.parent.mkdir(exist_ok=True)
    with DATA_FILE.open("w", encoding="utf-8") as file:
        json.dump(products, file, indent=2)

def find_product(product_id):
    products = load_products()
    for product in products:
        if product.get("id") == product_id:
            return product
    return None

def parse_tags(value):
    if not value:
        return []

    tags = []
    seen = set()
    for tag in value.split(","):
        clean_tag = tag.strip().lower()
        if clean_tag and clean_tag not in seen:
            tags.append(clean_tag)
            seen.add(clean_tag)
    return tags

def format_tags(tags):
    return ", ".join(tags or [])

def calculate_similarity(source_tags, target_tags):
    source_set = set(source_tags or [])
    target_set = set(target_tags or [])

    if not source_set or not target_set:
        return 0, []

    matched_tags = sorted(source_set.intersection(target_set))
    total_unique_tags = source_set.union(target_set)
    similarity = len(matched_tags) / len(total_unique_tags)
    return similarity, matched_tags

def get_recommendations(product, products, tag_type):
    recommendations = []
    source_tags = product.get(tag_type, [])

    if not source_tags:
        return recommendations

    for candidate in products:
        if candidate.get("id") == product.get("id"):
            continue

        if product.get("category") != candidate.get("category"):
            continue

        similarity, matched_tags = calculate_similarity(source_tags, candidate.get(tag_type, []))
        # A product is only recommended when it is same-category and has at least one shared tag
        if not matched_tags:
            continue

        final_score = min(similarity + 0.15, 1.0)

        recommendations.append(
            {
                "product": candidate,
                "matched_tags": matched_tags,
                "score": final_score,
                "score_percent": round(final_score * 100),
            }
        )

    recommendations.sort(key=lambda item: item["score"], reverse=True)
    return recommendations[:4]

def generate_ai_tags(product):
    refresh_environment()
    api_key = os.getenv("OPENAI_API_KEY")
    model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

    if not api_key:
        return None, "OPENAI_API_KEY is not configured."

    prompt = (
        "Generate exactly 5 concise e-commerce product tags for the product below.\n"
        "Use lowercase only.\n"
        "Avoid long phrases.\n"
        "Return only valid JSON array of strings.\n"
        f"Product name: {product.get('name', '')}\n"
        f"Category: {product.get('category', '')}\n"
        f"Description: {product.get('description', '')}"
    )

    try:
        client = OpenAI(api_key=api_key)
        response = client.responses.create(
            model=model,
            input=prompt,
            temperature=0.2,
        )
        content = response.output_text.strip()
    except Exception:
        return None, "AI tag generation failed. Please check your API key and model settings."

    try:
        tags = json.loads(content)
    except json.JSONDecodeError:
        return None, "AI returned invalid JSON. Please try again."

    if not isinstance(tags, list) or len(tags) != 5 or not all(isinstance(tag, str) for tag in tags):
        return None, "AI response must contain exactly 5 tag strings."

    clean_tags = []
    seen = set()
    for tag in tags:
        clean_tag = tag.strip().lower()
        if clean_tag and clean_tag not in seen:
            clean_tags.append(clean_tag)
            seen.add(clean_tag)

    if len(clean_tags) != 5:
        return None, "AI response must contain exactly 5 unique tags."

    return clean_tags, None

def get_products_or_error():
    try:
        return load_products(), None
    except ProductDataError as error:
        return [], str(error)

def get_comparison_rows(manual_recommendations, ai_recommendations):
    manual_average = average_score(manual_recommendations)
    ai_average = average_score(ai_recommendations)

    if ai_average > manual_average:
        note = "AI tags produced stronger recommendation matches for this product."
    else:
        note = "Manual tags produced similar or stronger matches for this product."

    return [
        {
            "method": "Manual tags",
            "average_score": manual_average,
            "matched_count": total_matched_tags(manual_recommendations),
            "note": note,
        },
        {
            "method": "AI tags",
            "average_score": ai_average,
            "matched_count": total_matched_tags(ai_recommendations),
            "note": note,
        },
    ]

def average_score(recommendations):
    if not recommendations:
        return 0
    return round(sum(item["score"] for item in recommendations) / len(recommendations) * 100)

def total_matched_tags(recommendations):
    return sum(len(item["matched_tags"]) for item in recommendations)

@app.route("/")
def index():
    products, data_error = get_products_or_error()
    return render_template("index.html", products=products, data_error=data_error)

@app.route("/products/<int:product_id>")
def product_detail(product_id):
    products, data_error = get_products_or_error()
    if data_error:
        return render_template("product.html", product=None, data_error=data_error)

    product = next((item for item in products if item.get("id") == product_id), None)
    if not product:
        return render_template("product.html", product=None, data_error="Product not found."), 404

    manual_recommendations = get_recommendations(product, products, "manual_tags")
    ai_recommendations = get_recommendations(product, products, "ai_tags")

    return render_template(
        "product.html",
        product=product,
        data_error=None,
        manual_recommendations=manual_recommendations,
        ai_recommendations=ai_recommendations,
        openai_configured=is_openai_configured(),
        format_tags=format_tags,
    )

@app.route("/products/<int:product_id>/save", methods=["POST"])
def save_product(product_id):
    products, data_error = get_products_or_error()
    if data_error:
        flash(data_error, "error")
        return redirect(url_for("product_detail", product_id=product_id))

    product = next((item for item in products if item.get("id") == product_id), None)
    if not product:
        flash("Product not found.", "error")
        return redirect(url_for("index"))

    product["name"] = request.form.get("name", "").strip()
    product["description"] = request.form.get("description", "").strip()
    product["category"] = request.form.get("category", "").strip()
    product["manual_tags"] = parse_tags(request.form.get("manual_tags", ""))
    product["ai_tags"] = parse_tags(request.form.get("ai_tags", ""))

    save_products(products)
    flash("Product saved successfully.", "success")
    return redirect(url_for("product_detail", product_id=product_id))

@app.route("/products/<int:product_id>/generate-tags", methods=["POST"])
def generate_tags(product_id):
    products, data_error = get_products_or_error()
    if data_error:
        flash(data_error, "error")
        return redirect(url_for("product_detail", product_id=product_id))

    product = next((item for item in products if item.get("id") == product_id), None)
    if not product:
        flash("Product not found.", "error")
        return redirect(url_for("index"))

    generated_tags, error = generate_ai_tags(product)
    if error:
        flash(error, "error")
        return redirect(url_for("product_detail", product_id=product_id))

    product["ai_tags"] = generated_tags
    save_products(products)
    flash("AI tags generated and saved successfully.", "success")
    return redirect(url_for("product_detail", product_id=product_id))

@app.route("/recommendations")
def recommendations():
    products, data_error = get_products_or_error()
    selected_product = None
    manual_recommendations = []
    ai_recommendations = []
    comparison_rows = []

    if products and not data_error:
        selected_id = request.args.get("product_id", type=int) or products[0].get("id")
        selected_product = next((item for item in products if item.get("id") == selected_id), products[0])
        manual_recommendations = get_recommendations(selected_product, products, "manual_tags")
        ai_recommendations = get_recommendations(selected_product, products, "ai_tags")
        comparison_rows = get_comparison_rows(manual_recommendations, ai_recommendations)

    return render_template(
        "recommendations.html",
        products=products,
        selected_product=selected_product,
        manual_recommendations=manual_recommendations,
        ai_recommendations=ai_recommendations,
        comparison_rows=comparison_rows,
        data_error=data_error,
    )

if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)
