
"""Customer-facing texts per language. Add a new language by adding one dict."""
from app.models.tables import Store

TEXTS = {
    "english": {
        "greeting": "Hello {name}! Your order #{order_id}:",
        "line": "- {product} ({label}) x {qty} = {currency} {amount}",
        "total": "Total: {currency} {total} (Cash on Delivery)",
        "address": "Address: {address}",
        "options": "Reply:\n1 = Confirm\n2 = Change address/item\n3 = Cancel",
        "help": "Sorry, I did not understand. Reply: 1 = Confirm, 2 = Change, 3 = Cancel",
        "handoff": "Our team will contact you shortly. Thank you.",
        "change_ack": "Okay, our team will contact you.",
        "call_ack": "Thank you! Our team will call you to verify your order.",
        "cancelled": "Order #{order_id} has been cancelled. Thank you.",
        "confirmed": "Thank you! Order #{order_id} is confirmed.",
        "question_footer": "Reply 1 to confirm or 3 to cancel.",
        "reminder": "Hello {name}! Order #{order_id} ({total}) is due for delivery today.",
        "ask_variant_id": "Which item would you like?\n{items}",
        "ask_name": "Your name, please?",
        "ask_city": "Which city?",
        "ask_address": "Your full address (house, street, area)?",
        "will_call": "We have your order. Our team will call you to check it.",
        "draft_handoff": "Our team will contact you to finish your order.",
        "voice_failed": "Sorry, we could not hear your voice note. Please type it.",
        "packing": "Order #{order_id} is being packed and will be dispatched soon.",
        "dispatched": "Order #{order_id} has been dispatched. Tracking: {tracking}",
        "out_for_delivery": "Order #{order_id} is out for delivery today. Please keep the cash ready.",
        "order_status": "Order #{order_id}: {status}. Tracking: {tracking}",
        "delivery_failed": "We could not deliver order #{order_id}. What time should the rider come?",
        "preference_saved": "Noted. We will try to deliver order #{order_id} at that time.",
    },
    "roman_urdu": {
        "greeting": "Assalam o Alaikum {name}! Aap ka order #{order_id}:",
        "line": "- {product} ({label}) x {qty} = {currency} {amount}",
        "total": "Total: {currency} {total} (Cash on Delivery)",
        "address": "Address: {address}",
        "options": "Reply karein:\n1 = Confirm\n2 = Address/item change\n3 = Cancel",
        "help": "Maazrat, samajh nahi aaya. Reply karein: 1 = Confirm, 2 = Change, 3 = Cancel",
        "handoff": "Hamari team aap se jald rabta karegi. Shukriya.",
        "change_ack": "Theek hai, hamari team aap se rabta karegi.",
        "call_ack": "Shukriya! Verification ke liye hamari team aap ko call karegi.",
        "cancelled": "Order #{order_id} cancel kar diya gaya hai. Shukriya.",
        "confirmed": "Shukriya! Order #{order_id} confirm ho gaya hai.",
        "question_footer": "Confirm ke liye 1, cancel ke liye 3 likhein.",
        "reminder": "{name}, aap ka order #{order_id} ({total}) aaj deliver hona hai.",
        "ask_variant_id": "Aap ko konsa item chahiye?\n{items}",
        "ask_name": "Apna naam bata dein?",
        "ask_city": "Kaunsa sheher (city)?",
        "ask_address": "Apna poora address bhejein (ghar, gali, area)?",
        "will_call": "Aap ka order mil gaya. Hamari team call kar ke check karegi.",
        "draft_handoff": "Order mukammal karne ke liye hamari team aap se rabta karegi.",
        "voice_failed": "Voice note samajh nahi aaya. Meharbani kar ke likh kar bhejein.",
        "packing": "Aap ka order #{order_id} pack ho raha hai, jald dispatch hoga.",
        "dispatched": "Order #{order_id} dispatch ho gaya. Tracking: {tracking}",
        "out_for_delivery": "Order #{order_id} aaj deliver hoga. Cash tayyar rakhein.",
        "order_status": "Order #{order_id}: {status}. Tracking: {tracking}",
        "delivery_failed": "Order #{order_id} deliver nahi ho saka. Rider kis waqt aaye?",
        "preference_saved": "Note kar liya. Order #{order_id} usi waqt bhejne ki koshish karenge.",
    },
}


def text(store: Store, key: str, **values) -> str:
    language = TEXTS.get(store.reply_language, TEXTS["english"])
    return language[key].format(**values)
