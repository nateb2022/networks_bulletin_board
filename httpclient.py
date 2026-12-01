import json
import socket
import threading
#This is our node for the queue
def take_arg(text):
        """Return (first_arg, rest). The arg may be "double quoted" to include spaces."""
        text = text.lstrip()
        if text.startswith('"'):
            end = text.find('"', 1)
            if end == -1:
                raise ValueError("Missing closing quote")
            return text[1:end], text[end + 1:].strip()
        arg, _, rest = text.partition(" ")
        return arg, rest.strip()
class _Node:
    def __init__(self, value):
        self.value = value
        self.next = None
class EmptyQueueException(Exception):
    pass
#Buidling a queue class to store responses from the server. This will allow for multiple responses to be stored and processed in order.
#This queue will also be able to handle different types of responses, such as text or binary data, and will be able to handle different types of requests, such as GET or POST.
class queue:
    def __init__(self):
        #These are our internal pointers to the head and tail of the queue, as well as a size counter and a condition variable for thread synchronization.
        self._head = None
        self._tail = None
        self._size = 0
        #this threading condition will allow us to synchronize access to the queue between multiple threads, ensuring that only one thread can modify the queue at a time.
        self._cond = threading.Condition()

    def put(self, value):
        node = _Node(value)
        #checks if the thread lock is free
        with self._cond:
            #If the queue is empty, set the head and tail to the new node. Otherwise, add the new node to the end of the queue and update the tail pointer.
            if self._tail is None:
                self._head = self._tail = node
            else:
                self._tail.next = node
                self._tail = node
            self._size += 1
            self._cond.notify()
# We have to force get, as well as pop to occur in the same lock
# otherwise we could have a race condition where the queue is empty when we try to pop, but not when we check the size.
# This would cause an exception to be raised, even though there is an item in the queue.
    def get(self, timeout=None):
        #grabs the thread lock
        with self._cond:
            # waits for the queue to have an item to pop, if the queue is empty it will wait for a specified timeout period before raising an exception.
            if not self._cond.wait_for(lambda: self._size > 0, timeout):
                raise EmptyQueueException("Queue is empty")
            #if we call pop, the queue is not empty, so we can grab the front node
            return self.pop()
    def pop(self):
        #using the thread lock, we grab the front node object, change the head pointer to the next node, and return the value of the front node. If the queue is empty, we raise an exception.
        node = self._head
        self._head = node.next
        if self._head is None:
            self._tail = None
        self._size -= 1
        return node.value
    def get_nowait(self):
        with self._cond:
            #this is a non-blocking version of get, it will raise an exception if the queue is empty, rather than waiting for an item to be added, saves threads from being blocked if they are waiting for an item to be added to the queue.
            if self._size == 0:
                raise EmptyQueueException("Queue is empty")
            return self.pop()
    def is_empty(self):
        with self._cond:
            return self._size == 0
    
    def __len__(self):
        with self._cond:
            return self._size

class HttpClient:
    def __init__(self, host="localhost", server_port=6789):
        self.socket = socket.create_connection((host, server_port))
        self.reader = self.socket.makefile("rb")
        self.responses = queue() #These are replies
        self.notifications = queue() #These are captured notifications from the server
        self.lock = threading.Lock()
        self.username = None
        #Thread that will read the socket, and place the responses in the queue.
        threading.Thread(target=self._read_loop, daemon=True).start()
        threading.Thread(target=self._notification_loop, daemon=True).start()
    def _notification_loop(self):
        while True:
            try:
                raw = notification = self.notifications.get()
                # Process the notification
            except EmptyQueueException:
                continue
            try:
                note = json.loads(raw)
            except ValueError:
                continue
            body = note.get("body", {})
            if note.get("type") == "new-message":
                print(f"\n[Group {body['group-id']}] new message #{body['message-id']} "
                      f"from {body['sender']}: {body['subject']}")
            elif note.get("type") == "user-connect":
                print(f"\n[Group {body['group-id']}] {body['username']} joined")
            elif note.get("type") == "user-disconnect":
                print(f"\n[Group {body['group-id']}] {body['username']} left")
                
    def connect(self, username):
        result = self.send_request("POST", "/connection", {"username": username})
        if result is None:
            return False
        status, data = result
        if status == 201:
            self.username = username
            print(f"Connected as {username}")
            return True
        #400 Cases
        print(f"Connection Failed: {data['message'] if data else status}")
        return False
    
    def _read_loop(self):
        try:
            while True:
                line = self.reader.readline()
                if not line:
                    break
                line = line.decode("utf-8").rstrip("\r\n")
                if line.startswith("HTTP/"):
                    #Grab status line
                    status_line = int(line.split(" ")[1])

                    #read headers
                    content_length = 0
                    while True:
                        header = self.reader.readline().decode("utf-8").rstrip("\r\n")
                        if header == "":
                            break
                        name, _, value = header.partition(":")

                        if name.lower() == "content-length":
                            content_length = int(value.strip())

                    #read body
                    body = self.reader.read(content_length).decode("utf-8")
                    #throw the response in the response queue
                    self.responses.put((status_line, body))

                #for notifications, we will just put them in the notification queue
                elif line.startswith("{"):
                    self.notifications.put(line)
        except:
            print("Error occurred while reading from the socket/Connection Lost")
    def send_request(self, method, path, params):
            try:
                #checks for parameters and appends them to the path if they exist
                query_string = "" #this is a catch for requests without params
                if params:
                    
                    parts = []
                    for key, value in params.items():
                        #Escapes quotes and backslashes in the parameter values to ensure they are properly formatted for the query string.
                        escaped = str(value).replace("\\", "\\\\").replace('"', '\\"')
                        #attaches a key to a vaulue for the request
                        parts.append(f'{key}="{escaped}"')
                    #Builds the query string in the "?key="value"&"key2="value2" format and appends it to the path.
                    query_string = "?" + "&".join(parts)
                #Build the final request line:
                request_line = f"{method} {path}{query_string} HTTP/1.0\r\n\r\n"
                with self.lock:
                    #sends the request line to the server and waits for a response to be placed in the response queue.
                    self.socket.sendall(request_line.encode('utf-8'))
                    status_line, body = self.responses.get(timeout=5)
                data = json.loads(body) if body else None
                return status_line, data

            except (EmptyQueueException, OSError, ValueError) as ex:
                print(f"Request Failed: {ex}")
                return None
               
              
    def _call(self, method, path, params, show=True):
        result = self.send_request(method, path, params or {})
        if result is None:
            return None
        status, data = result
        if show:
            if status >= 400 and data:
                print(f"Error: {data.get('message',status)}")
            else:
                print(status, data)
        return result
    def disconnect(self):
        """Close the HTTP connection"""
        try:
            if self.socket:
                self.socket.close()
        except OSError as ex:
            print(f"IOException: {ex}")

    def create_post(self, params):
        return self._call("POST", "/messages", params)
    def join_group(self, params, show=False):
        """Join a specific group on the server"""
        result = self._call("POST", "/groups", params, show=False)
        if result is None:
            return None
        status, data = result
        if status != 201:
            print(f"Error joining group: {data['message'] if data else status}")
            return None
        print(f"Successfully joined group: {params['group']}")
        self.show_group_messages(params)
        self.get_users(params)
        return result
    def get_users(self, params):
        return self._call("GET", "/connection", params)
    def get_message(self, params):
        return self._call("GET", "/messages", params)
    def show_groups(self):
        return self._call("GET", "/groups", {})
    def my_groups(self):
        """Show the groups I am a member of"""
        return self._call("GET", "/mygroups", {})
    def leave_group(self,params):
        """Leave a specific group"""
        return self._call("DELETE", "/groups", params)
    def show_group_messages(self, params):
        """Show recent messages in a specific group"""
        return self._call("GET", "/messages", params)

if __name__ == "__main__":
    try:
        client = HttpClient()
    except OSError as ex:
        print(f"Could not connect to the server: {ex}")
        raise SystemExit(1)
    while True:
        name = input("Choose a username: ")
        if client.connect(name):
            break
    print("Welcome to the Bulletin Board Client! type exit to quit and help for a list of commands.")
    try:
        while True:
            command = input("Enter command: ")
            if command.lower() == "exit":
                print("Disconnecting from the server...")
                client.disconnect()
                client.socket = None
                break
            elif command.lower() == "help":
                print("Available commands:")
                print("  exit - disconnect and exit the client")
                print("  post \"<group_name>\" \"<subject>\" <body> - Create a new post with the specified message")
                print("  help - Show this help message")
                print("  show_groups - Show all available groups")
                print("  my_groups - Show the groups I am a member of")
                print("  leave_group \"<group_name>\" - Leave a specific group")
                print("  show_group_messages \"<group_name>\" - Show 2 recent messages in a specific group")
                print("  join \"<group_name>\" - Join a specific group")
                print("  get_users \"<group_name>\" - Get the list of users in a group")
                print("  get_message \"<group_name>\" <message_id> - Get a specific message")
            elif command.lower().startswith("join "):
                group = command.split(" ", 1)[1].strip().strip('"')
                client.join_group({"group": group})
            elif command.lower() == "show_groups":
                response = client.show_groups()
            elif command.lower() == "my_groups":
                response = client.my_groups()
            elif command.lower().startswith("leave_group "):
                group = command.split(" ", 1)[1].strip().strip('"')
                if not group:
                    print('Use: leave_group "<group_name>"')
                else:
                    client.leave_group({"group": group})
            elif command.lower().startswith("show_group_messages "):
                group = command.split(" ", 1)[1].strip().strip('"')
                if not group:
                    print('Use: show_group_messages "<group_name>"')
                else:
                    client.show_group_messages({"group": group})
            elif command.lower().startswith("get_users "):
                group = command.split(" ", 1)[1].strip().strip('"')
                client.get_users({"group": group})
            elif command.lower().startswith("get_message "):
                # splits the command into its components
                try:
                    group, message_id = take_arg(command[len("get_message "):])
                except ValueError as ex:
                    print(ex)
                    continue
                client.get_message({"group": group, "messageId": message_id})
            elif command.lower().startswith("post "):
                # splits the command into its components
                try:
                    group, rest = take_arg(command[len("post "):])
                    subject, body = take_arg(rest)
                except ValueError as ex:
                    print(ex)
                    continue
                if not group or not subject or not body:
                    print('Use: post <group> <subject> <body>   (quote names with spaces)')
                else:
                    client.create_post({"group": group, "subject": subject, "body": body})
            
            else:
                print("Unknown command. Type 'help' for a list of commands.")
                continue
    except KeyboardInterrupt:
        print("\n Interrupt, Client shutting down.")
    finally:
        client.disconnect()