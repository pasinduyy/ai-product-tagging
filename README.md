# Impact of AI-Based Product Tagging on the Accuracy of E-commerce Recommendations

The app demonstrates how product recommendations can differ when using short manual tags compared with more descriptive AI-generated tags.

## Purpose

The project provides a simple full-stack demonstration for screenshots, testing, and research evidence. It uses a JSON product catalogue, backend AI tag generation, and a basic recommendation engine based on tag similarity.

## Installation

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python app.py
```

Open the app at:

```text
http://127.0.0.1:5000
```

## Environment Variables

Create `.env` from `.env.example`:

```powershell
copy .env.example .env
```

Then add your OpenAI API key:

```text
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=gpt-4.1-mini
```

The API key is used only by the Flask backend. It is not exposed in browser JavaScript.

## Main Features

- Product listing page with simple product cards.
- Load more button that initially shows 10 products.
- Product details page with editable product fields.
- Manual tag and AI tag comparison on each product page.
- Backend AI tag generation using the OpenAI API.
- Recommendation demonstration page for research screenshots.
- Product data stored only in `data/products.json`.

## Recommendation Logic

Recommendations are calculated using Jaccard similarity:

```text
similarity = matched_tags_count / total_unique_tags_count
```

The app compares the selected product tags with products in the same category. It excludes the selected product and only recommends products with at least one matching tag. If there are no matching tags, no recommendation is shown for that method.

After a same-category product has at least one matching tag, the app adds a small category bonus:

```text
final_score = similarity + 0.15
```

The final score is capped at `1.0`. The top 4 products are shown for manual tags and AI tags separately.

## AI Tag Generation

AI tags are generated on the backend from the product name, category, and description. The app asks OpenAI to return exactly 5 concise lowercase e-commerce tags as a JSON array.

The response is validated before saving:

- It must be valid JSON.
- It must contain exactly 5 strings.
- Tags are stripped, lowercased, and deduplicated.
- Invalid or failed API responses show a friendly error instead of crashing the app.

## Data Storage

All product data is stored in:

```text
data/products.json
```

No database server is required.
