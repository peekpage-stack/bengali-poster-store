"""
PeekPage Realistic High-Traffic Load Testing Suite (Locust)
-----------------------------------------------------------
Targets 5,000 customer visits/minute (~83.3 visits/sec average) with realistic
browsing journeys (homepage, unified catalogue pagination, posters, merchandise,
categories, search, product details, and optional authenticated pricing/checkout
preview).

SAFETY:
- Run ONLY against staging or isolated test infrastructure with synthetic data.
- NEVER run against live Razorpay or production PostgreSQL without approval.

Usage example:
  locust -f backend/loadtests/locustfile.py --host=https://staging.peekpage.in \
         --users 250 --spawn-rate 25 --run-time 5m --headless --csv=load_results
"""

import random
from locust import HttpUser, between, task


SEARCH_TERMS = ["ray", "tagore", "kolkata", "cinema", "coffee", "tote", "mug", "tee"]
PRODUCT_TYPES = ["all", "poster", "merchandise"]


class PeekPageShopper(HttpUser):
    """Simulates a realistic PeekPage customer browsing session."""

    # Average ~3-5 requests per visit across 1-3s think time -> 250-350 concurrent users ≈ 5,000 visits/min
    wait_time = between(0.8, 2.5)

    def on_start(self):
        self.poster_ids = []
        self.merch_slugs = []
        with self.client.get("/api/homepage/products/?limit=8", name="/api/homepage/products/", catch_response=True) as res:
            if res.status_code == 200:
                data = res.json() or {}
                self.poster_ids = [p["id"] for p in (data.get("featured_posters") or []) if p.get("id")]
                self.merch_slugs = [m["slug"] for m in (data.get("featured_merchandise") or []) if m.get("slug")]
            else:
                res.failure(f"Homepage failed: {res.status_code}")

    @task(5)
    def load_homepage(self):
        self.client.get("/api/homepage/products/?limit=8", name="/api/homepage/products/")

    @task(4)
    def browse_unified_catalog(self):
        p_type = random.choice(PRODUCT_TYPES)
        page = random.choice([1, 1, 2])
        self.client.get(
            f"/api/products/unified/?product_type={p_type}&page={page}&page_size=12&in_stock=true",
            name="/api/products/unified/",
        )

    @task(3)
    def browse_posters(self):
        self.client.get("/api/products/", name="/api/products/")

    @task(2)
    def browse_categories(self):
        self.client.get("/api/products/public-categories/", name="/api/products/public-categories/")

    @task(2)
    def browse_merchandise(self):
        self.client.get("/api/merchandise/products/?page=1&page_size=12", name="/api/merchandise/products/")

    @task(2)
    def search_catalog(self):
        term = random.choice(SEARCH_TERMS)
        self.client.get(
            f"/api/products/unified/?search={term}&page=1&page_size=12",
            name="/api/products/unified/?search=*",
        )

    @task(3)
    def view_poster_detail_and_quote(self):
        if not self.poster_ids:
            return
        pid = random.choice(self.poster_ids)
        self.client.get(f"/api/products/{pid}/", name="/api/products/[id]/")
        self.client.post(
            "/api/pricing/calculate/",
            json={"poster_id": pid, "size": random.choice(["A5", "A4", "A3"]), "quantity": random.choice([1, 2, 4, 7]), "is_framed": random.choice([False, True])},
            name="/api/pricing/calculate/",
        )

    @task(2)
    def view_merchandise_detail(self):
        if not self.merch_slugs:
            return
        slug = random.choice(self.merch_slugs)
        self.client.get(f"/api/merchandise/products/{slug}/", name="/api/merchandise/products/[slug]/")

    @task(1)
    def check_global_pricing(self):
        self.client.get("/api/products/global-pricing/", name="/api/products/global-pricing/")

    @task(1)
    def health_check(self):
        self.client.get("/health/live/", name="/health/live/")
