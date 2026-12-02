import json
import socket
import tkinter as tk
from tkinter import ttk
from httpclient import HttpClient

HOST = "localhost"
PORT = 6789

class GuiHttpClient(HttpClient):
    # Remove notification loop functionality, done separately below
    def _notification_loop(self):
        pass

    # Add a None to the queue as a signal that the connection is lost
    def _read_loop(self):
        super()._read_loop()
        self.notifications.put(None)

    # This should (?) shut down the socket and close the connection by calling socket.shutdown() in addition to the disconnect's socket.close()
    def disconnect(self):
        try:
            self.socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        super().disconnect()

class GUI:
    def __init__(self, root):
        self.root = root
        root.title("Bulletin Board Client")
        # UI element trackers
        self.client = None
        self.active_group = None
        self.joined = {}
        self.listed_ids = []

        self.build_ui()
        self.set_connected(False)
        self.grab()

    # Tkinter stuff starts here in full force
    # Much of this is ugly boilerplate formatting, so I will not comment on much
    def build_ui(self):
        root = self.root
        root.columnconfigure(1, weight=1)
        root.rowconfigure(1, weight=1)

        # Connection
        connection = ttk.LabelFrame(root, text="Connection")
        connection.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        self.user_var = tk.StringVar()
        ttk.Label(connection, text="Username").grid(row=0, column=0, padx=6, pady=6)
        ttk.Entry(connection, textvariable=self.user_var, width=16).grid(row=0, column=1)
        self.connect_btn = ttk.Button(connection, text="Connect", command=self.connect)
        self.connect_btn.grid(row=0, column=2, padx=12)
        self.disconnect_btn = ttk.Button(connection, text="Disconnect", command=self.disconnect)
        self.disconnect_btn.grid(row=0, column=3)

        # Left column
        left = ttk.Frame(root)
        left.grid(row=1, column=0, sticky="ns", padx=(8, 4))
        left.rowconfigure(1, weight=1)

        boards = ttk.LabelFrame(left, text="Boards")
        boards.grid(row=0, column=0, sticky="ew", pady=4)
        self.group_list = tk.Listbox(boards, height=6, width=28, exportselection=False)
        self.group_list.pack(padx=6, pady=4)
        row = ttk.Frame(boards)
        row.pack(pady=(0, 6))
        ttk.Button(row, text="Join", command=self.join_group).pack(side="left", padx=2)
        ttk.Button(row, text="Leave", command=self.leave_group).pack(side="left", padx=2)

        users = ttk.LabelFrame(left, text="Users")
        users.grid(row=1, column=0, sticky="nsew", pady=4)
        self.user_list = tk.Listbox(users, width=28, height=12)
        self.user_list.pack(fill="both", expand=True, padx=6, pady=6)

        # Right column
        right = ttk.Frame(root)
        right.grid(row=1, column=1, sticky="nsew", padx=(4, 8))
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)

        msgs = ttk.LabelFrame(right, text="Messages")
        msgs.grid(row=0, column=0, sticky="nsew", pady=4)
        msgs.columnconfigure(0, weight=1)
        msgs.rowconfigure(1, weight=1)
        top = ttk.Frame(msgs)
        top.grid(row=0, column=0, sticky="ew", padx=6, pady=6)
        ttk.Label(top, text="Active board").pack(side="left")
        self.board_box = ttk.Combobox(top, state="readonly", width=24)
        self.board_box.pack(side="left", padx=6)
        self.board_box.bind("<<ComboboxSelected>>", self.on_board_selected)

        tree_frame = ttk.Frame(msgs)
        tree_frame.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 6))
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(tree_frame, columns=("id", "sender", "date", "subject"), show="headings", height=6)
        for col, text, width in (("id", "Message ID", 90), ("sender", "Sender", 120), ("date", "Post Date", 160), ("subject", "Subject", 300)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<Double-1>", lambda e: self.open_message())

        message = ttk.LabelFrame(right, text="Get message by ID")
        message.grid(row=1, column=0, sticky="ew", pady=4)
        message.columnconfigure(1, weight=1)
        ttk.Label(message, text="Message ID").grid(row=0, column=0, padx=6, pady=6)
        self.message_id_entry = ttk.Entry(message)
        self.message_id_entry.grid(row=0, column=1, sticky="ew", padx=6, pady=6)
        ttk.Button(message, text="Get message", command=self.get_message_by_id).grid(row=0, column=2, padx=6, pady=6)

        post = ttk.LabelFrame(right, text="Post a message")
        post.grid(row=2, column=0, sticky="ew", pady=4)
        post.columnconfigure(1, weight=1)
        ttk.Label(post, text="Subject").grid(row=0, column=0, padx=6, pady=4, sticky="w")
        self.subject_entry = ttk.Entry(post)
        self.subject_entry.grid(row=0, column=1, sticky="ew", padx=6, pady=4)
        ttk.Label(post, text="Body").grid(row=1, column=0, padx=6, sticky="nw")
        self.body_text = tk.Text(post, height=4)
        self.body_text.grid(row=1, column=1, sticky="ew", padx=6, pady=4)
        ttk.Button(post, text="Post", command=self.post_message).grid(row=2, column=1, sticky="e", padx=6, pady=(0, 6))

        # Server activity
        act = ttk.LabelFrame(root, text="Server activity")
        act.grid(row=2, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        act.columnconfigure(0, weight=1)
        self.log_text = tk.Text(act, height=10, state="disabled")
        self.log_text.grid(row=0, column=0, sticky="ew", padx=(6, 0), pady=6)
        sb = ttk.Scrollbar(act, command=self.log_text.yview)
        sb.grid(row=0, column=1, sticky="ns", padx=(0, 6), pady=6)
        self.log_text.configure(yscrollcommand=sb.set)

    def set_connected(self, connected):
        self.connect_btn.config(state="disabled" if connected else "normal")
        self.disconnect_btn.config(state="normal" if connected else "disabled")

    # Put text in the box at the bottom
    def log(self, text):
        self.log_text.config(state="normal")
        self.log_text.insert("end", text + "\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    # Make a request to the server and return (ok, data) where ok is True if the request succeeded and data is the response body (or None if there was no response)
    def call(self, method, path, params=None):
        if not self.client:
            self.log("Not connected")
            return False, None
        result = self.client.send_request(method, path, params)
        if result is None:
            self.log("Request failed (no response)")
            return False, None
        status, data = result
        if status >= 400:
            self.log(f"Error: {data.get('message', status) if data else status}")
            return False, None
        return True, data

    # Connect to the server and start up the client, assuming the username is valid
    def connect(self):
        name = self.user_var.get().strip()
        if not name:
            return
        client = GuiHttpClient(HOST, PORT)
        result = client.send_request("POST", "/connection", {"username": name})
        if result is None or result[0] != 201:
            msg = result[1].get("message") if result and result[1] else "no response"
            self.log(f"Connection failed: {msg}")
            client.disconnect()
            return
        client.username = name
        self.client = client
        self.set_connected(True)
        self.log(f"Connected as {name}")
        self.refresh_groups()
        self.select_board(0)

    # Pretty self-explanatory other than the spaghetti of cleanup
    def disconnect(self):
        if self.client:
            client, self.client = self.client, None
            client.disconnect()
            self.log("Disconnected")
        self.active_group = None
        self.joined, self.listed_ids = {}, []
        self.group_list.delete(0, "end")
        self.user_list.delete(0, "end")
        self.tree.delete(*self.tree.get_children())
        self.board_box.set("")
        self.board_box["values"] = ()
        self.set_connected(False)

    # Groups
    def refresh_groups(self):
        ok1, mine = self.call("GET", "/mygroups")
        ok2, other = self.call("GET", "/groups")
        if not (ok1 and ok2):
            return
        self.joined = {g["group-id"]: g["name"] for g in mine["groups"]}
        others = {g["group-id"]: g["name"] for g in other["groups"]}

        everything = dict(others)
        everything.update(self.joined)
        self.listed_ids = sorted(everything)
        self.group_list.delete(0, "end")
        for groupID in self.listed_ids:
            suffix = "  (joined)" if groupID in self.joined else ""
            self.group_list.insert("end", f"{groupID} - {everything[groupID]}{suffix}")

        self.board_box["values"] = [f"{groupID} - {self.joined[groupID]}" for groupID in sorted(self.joined)]
        if self.active_group in self.joined:
            self.board_box.set(f"{self.active_group} - {self.joined[self.active_group]}")

    def selected_group(self):
        sel = self.group_list.curselection()
        if not sel:
            return None
        return self.listed_ids[sel[0]]

    def join_group(self):
        groupID = self.selected_group()
        if groupID is None:
            return
        ok, _ = self.call("POST", "/groups", {"group": groupID})
        if ok:
            self.log(f"Joined group {groupID}")
            self.refresh_groups()

    def leave_group(self):
        groupID = self.selected_group()
        if groupID is None:
            return
        ok, _ = self.call("DELETE", "/groups", {"group": groupID})
        if not ok:
            return
        self.log(f"Left group {groupID}")
        self.refresh_groups()
        if self.active_group == groupID:
            remaining = sorted(self.joined)
            if remaining:
                self.select_board(remaining[0])
            else:
                self.active_group = None
                self.board_box.set("")
                self.tree.delete(*self.tree.get_children())
                self.user_list.delete(0, "end")

    def on_board_selected(self, _event):
        self.select_board(int(self.board_box.get().split(" - ")[0]))

    def select_board(self, groupID):
        if groupID not in self.joined:
            return
        self.active_group = groupID
        self.board_box.set(f"{groupID} - {self.joined[groupID]}")
        self.load_messages()
        self.refresh_users()

    def load_messages(self):
        self.tree.delete(*self.tree.get_children())
        ok, data = self.call("GET", "/messages", {"group": self.active_group, "all": "true"})
        if ok:
            for message in sorted(data["messages"], key=lambda m: m["message-id"]):
                self.add_message_row(message)

    def add_message_row(self, message):
        # iid is the internal ID for this row
        iid = str(message["message-id"])
        if not self.tree.exists(iid):
            self.tree.insert("", "end", iid=iid, values=(message["message-id"], message["sender"], message["timestamp"], message["subject"]))

    def refresh_users(self):
        if self.active_group is None:
            return
        ok, data = self.call("GET", "/connection", {"group": self.active_group})
        if not ok:
            return
        self.user_list.delete(0, "end")
        for name in data["users"]:
            self.user_list.insert("end", name + (" (you)" if name == self.client.username else ""))

    def open_message(self):
        sel = self.tree.selection()
        if sel:
            self.message_id_entry.delete(0, "end")
            self.message_id_entry.insert(0, sel[0])
            self.get_message_by_id()

    def get_message_by_id(self):
        if self.active_group is None:
            self.log("Select an active board first")
            return
        message_id = self.message_id_entry.get().strip()
        ok, data = self.call("GET", "/messages",
                             {"group": self.active_group, "messageId": message_id})
        if ok:
            self.log(f"[Group {self.active_group}] Message #{message_id}: {data['message']}")

    def post_message(self):
        if self.active_group is None:
            return
        subject = self.subject_entry.get().strip()
        # The request is a single line, so newlines in the body are flattened to spaces
        body = " ".join(self.body_text.get("1.0", "end").split())
        if not subject or not body:
            return
        ok, data = self.call("POST", "/messages", {"group": self.active_group, "subject": subject, "body": body})
        if ok:
            self.log(f"Posted message {data['message-id']}")
            self.subject_entry.delete(0, "end")
            self.body_text.delete("1.0", "end")

    # Notifications
    def grab(self):
        client = self.client
        if client:
            while not client.notifications.is_empty():
                raw = client.notifications.get_nowait()
                if raw is None:
                    self.log("Connection lost")
                    self.disconnect()
                    break
                self.handle_notification(raw)
        self.root.after(100, self.grab)

    # Largely taken from httpclient.py
    def handle_notification(self, raw):
        try:
            note = json.loads(raw)
        except ValueError:
            return
        body = note.get("body", {})
        if note.get("type") == "new-message":
            self.log(f"[Group {body['group-id']}] new message #{body['message-id']} "
                     f"from {body['sender']}: {body['subject']}")
            if body["group-id"] == self.active_group:
                self.add_message_row(body)
        elif note.get("type") == "user-connect":
            self.log(f"[Group {body['group-id']}] {body['username']} joined")
            if body["group-id"] == self.active_group:
                self.refresh_users()
        elif note.get("type") == "user-disconnect":
            self.log(f"[Group {body['group-id']}] {body['username']} left")
            if body["group-id"] == self.active_group:
                self.refresh_users()

if __name__ == "__main__":
    root = tk.Tk()
    GUI(root)
    root.mainloop()