"""Two lists for the whole house: shopping and to do."""
import uuid

from homehub.addon import Addon, HubError, route

LISTS = ("shopping", "todo")


class Lists(Addon):
    id = "lists"
    name = "Lists"
    about = "A shopping list and a to-do list that everyone at home can use."
    page = "lists.html"

    def items(self, which):
        return self.data.get(which, [])

    def card(self):
        shopping, todo = ([i for i in self.items(w) if not i["done"]] for w in LISTS)
        if not shopping and not todo:
            return {"icon": "list", "value": "Nothing to do", "text": "The lists are empty"}
        rows = [{"text": i["text"], "note": note, "action": {"label": "Done", "post": "toggle", "body": {"list": which, "id": i["id"]}}}
                for which, note, items in (("shopping", "Shopping", shopping), ("todo", "To do", todo)) for i in items]
        return {"icon": "list", "value": f"{len(rows)} open", "text": f"{len(shopping)} to buy, {len(todo)} to do", "rows": rows[:6]}

    @route("GET", "all")
    def all(self, req):
        return {w: self.items(w) for w in LISTS}

    def change(self, req):
        b = req.json()
        if b.get("list") not in LISTS:
            raise HubError("There is no such list")
        return b, b["list"], [dict(i) for i in self.items(b["list"])]

    def keep(self, which, items):
        self.data.set(which, items)
        self.hub.emit("lists", {})
        self.hub.emit("cards", {})

    @route("POST", "add")
    def add(self, req):
        b, which, items = self.change(req)
        text = str(b.get("text", "")).strip()[:200]
        if not text:
            raise HubError("Type something first")
        self.keep(which, items + [{"id": uuid.uuid4().hex[:10], "text": text, "done": False}])

    @route("POST", "toggle")
    def toggle(self, req):
        b, which, items = self.change(req)
        for i in items:
            if i["id"] == b.get("id"):
                i["done"] = not i["done"]
        self.keep(which, items)

    @route("POST", "clear")
    def clear(self, req):
        _, which, items = self.change(req)
        self.keep(which, [i for i in items if not i["done"]])
