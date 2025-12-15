from flask import Flask, render_template, request, redirect, url_for
from models import db, Product,Purchase,PurchaseItem
from email_service import send_invoice_email
from math import ceil
app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///billing.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

DENOMS = [2000, 500, 200, 100, 50, 20, 10,5,2,1]

def setup_database():
    with app.app_context():

        db.create_all()

        if not Product.query.first():
            db.session.add_all([
                Product(product_id="P1", name="Pen", stock=100, price=10, tax_percent=5),
                Product(product_id="P2", name="Notebook", stock=50, price=50, tax_percent=12)
            ])
            db.session.commit()
@app.route("/", methods=["GET"])
def index():
    return render_template("base.html")

@app.route("/billing", methods=["GET", "POST"])
def billing():
    products = Product.query.all()
    if request.method == "POST":

        email = request.form["email"]
        paid_amount = float(request.form["paid_amount"])

        product_ids = request.form.getlist("product_id")
        quantities = request.form.getlist("quantity")

        denom_values = request.form.getlist("denomination_value")
        denom_counts = request.form.getlist("denomination_count")

        available_denoms = {
            int(v): int(c)
            for v, c in zip(denom_values, denom_counts)
            if int(c) > 0
        }


        items = []
        net_total = 0
        total_gst = 0

        for pid, qty in zip(product_ids, quantities):
            product = Product.query.filter_by(product_id=pid).first()
            qty = int(qty)

            base_price = product.price * qty
            gst_amount = base_price * (product.tax_percent / 100)
            total_price = base_price + gst_amount

            items.append({
                "product_id": product.product_id,
                "name": product.name,
                "qty": qty,
                "unit_price": product.price,
                "gst_percent": product.tax_percent,
                "gst_amount": round(gst_amount, 2),
                "total": round(total_price, 2)
            })

            net_total += base_price
            total_gst += gst_amount

            product.stock -= qty

        db.session.commit()

        gross_total = net_total + total_gst
        rounded_total = ceil(gross_total)
        balance = paid_amount - rounded_total

        if balance < 0:
            return render_template(
                "billing.html",
                error="Insufficient payment"
            )


        remaining =int(balance)

        change = {}

        for d in DENOMS:
            count = remaining // d
            if count > 0:
                change[d] = count
                remaining -= d * count
            else:
                change[d] = 0

        send_invoice_email(email, items)
        purchase = Purchase(
            customer_email=email,
            total_amount=rounded_total,
            paid_amount=paid_amount,
            balance=balance
        )
        db.session.add(purchase)
        db.session.commit()  # commit first to get purchase.id

        # Save items
        for item in items:
            purchase_item = PurchaseItem(
                purchase_id=purchase.id,
                product_name=item['name'],
                qty=item['qty'],
                unit_price=item['unit_price'],
                gst_percent=item['gst_percent'],
                gst_amount=item['gst_amount'],
                total=item['total']
            )
            db.session.add(purchase_item)

        db.session.commit()

        return render_template(
            "invoice.html",
            items=items,
            net_total=round(net_total, 2),
            total_gst=round(total_gst, 2),
            gross_total=round(gross_total, 2),
            rounded_total=rounded_total,
            paid_amount=paid_amount,
            balance=balance,
            change=change,
            DENOMS=DENOMS
        )

    return render_template("billing.html",products=products)

@app.route("/products")
def product_list():
    products = Product.query.all()
    return render_template("products/list.html", products=products)


@app.route("/products/new", methods=["GET", "POST"])
def product_create():
    if request.method == "POST":
        product = Product(
            product_id=request.form["product_id"],
            name=request.form["name"],
            stock=int(request.form["stock"]),
            price=float(request.form["price"]),
            tax_percent=float(request.form["tax_percent"])
        )
        db.session.add(product)
        db.session.commit()
        return redirect(url_for("product_list"))

    return render_template("products/form.html", product=None)


@app.route("/products/edit/<int:id>", methods=["GET", "POST"])
def product_edit(id):
    product = Product.query.get_or_404(id)

    if request.method == "POST":
        product.product_id = request.form["product_id"]
        product.name = request.form["name"]
        product.stock = int(request.form["stock"])
        product.price = float(request.form["price"])
        product.tax_percent = float(request.form["tax_percent"])

        db.session.commit()
        return redirect(url_for("product_list"))

    return render_template("products/form.html", products=products)


@app.route("/products/delete/<int:id>")
def product_delete(id):
    product = Product.query.get_or_404(id)
    db.session.delete(product)
    db.session.commit()
    return redirect(url_for("product_list"))

@app.route("/purchases", methods=["GET"])
def view_purchases():
    email = request.args.get("email")  # optional filter
    if email:
        purchases = Purchase.query.filter_by(customer_email=email).order_by(Purchase.created_at.desc()).all()
    else:
        purchases = Purchase.query.order_by(Purchase.created_at.desc()).all()

    return render_template("purchases.html", purchases=purchases)

@app.route("/purchase/<int:purchase_id>")
def purchase_details(purchase_id):
    purchase = Purchase.query.get_or_404(purchase_id)
    return render_template("purchase_details.html", purchase=purchase, items=purchase.items)


if __name__ == "__main__":
    setup_database()   # ✅ CALL ONCE
    app.run(debug=True)
