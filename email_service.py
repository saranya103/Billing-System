import threading, time
def send_invoice_email(email, invoice_data):
    def task():
        time.sleep(2)
        print(f"Invoice sent to {email}")
    threading.Thread(target=task).start()
