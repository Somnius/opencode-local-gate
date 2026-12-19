from api import fetch_user

def greeting(uid):
    return "Hello, " + fetch_user(uid)["name"]

def ids(uids):
    return [fetch_user(u)["id"] for u in uids]
