# app.py

from flask import Flask, render_template, jsonify, request
from database.base import Database 
from database.sales_manager.sale_reader import SaleReader
from database.client_payment_manager import ClientPaymentManager

# تغيير الاسم إلى flask_app لتفادي التداخل مع تطبيق سطح المكتب
flask_app = Flask(__name__)

db = Database()
sale_reader = SaleReader(db)
payment_manager = ClientPaymentManager(db)

@flask_app.route('/')
def index():
    return sales_page()

# 1. هذا المسار يعرض واجهة HTML (الهيكل الأساسي)
@flask_app.route('/sales')
def sales_page():
    return render_template('sales.html')

# 2. هذا المسار (API) يزود الجافاسكربت بالبيانات اللحظية عند التمرير
@flask_app.route('/api/sales')
def api_sales():
    page = int(request.args.get('page', 1))
    per_page = 30 
    offset = (page - 1) * per_page
    
    search = request.args.get('search', "")
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')

    sales_data = sale_reader.get_excel_style_transactions_paginated(
        search_text=search,
        start_date=start_date,
        end_date=end_date,
        limit=per_page,
        offset=offset
    )

    return jsonify(sales_data)

@flask_app.route('/versements')
def versements():
    payments_data = payment_manager.get_all_payments_history()
    return render_template('versements.html', payments=payments_data)

if __name__ == '__main__':
    flask_app.run(debug=True, host='0.0.0.0', port=5000)