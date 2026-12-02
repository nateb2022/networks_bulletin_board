import java.io.* ;
import java.net.* ;
import java.util.* ;
import java.time.*;
import java.time.format.*;
import java.nio.charset.StandardCharsets;

// Central server class. Establishes socket and starts a thread for each new connection
public final class BulletinBoardServer {
    public static void main(String[] args) throws Exception {
        int port = 6789;
        ServerSocket serverSocket = new ServerSocket(port);
        while (true) {
            listenForNewConnections(serverSocket);
        }
    }

    private static void listenForNewConnections(ServerSocket serverSocket) {
        Socket connection = null;
        try {
            connection = serverSocket.accept();
            createThread(connection);
        } catch (Exception e) {
            System.out.println(e);
            try {
                connection.close();
            } catch (Exception ex) {
                System.out.println(ex);
            }
        }
    }

    private static void createThread(Socket connection) throws Exception {
        OpenConnection conn = new OpenConnection(connection);
        new Thread(conn).start();
    }
}

// Object to represent an individual client's connection
// Bulletin board logic is handled by static vars
final class OpenConnection implements Runnable {
    static final String CRLF = "\r\n";

    // Groups are identified either by name or by their index in this list
    static final List<Group> groups = new ArrayList<>(Arrays.asList(
            new Group("Public"), new Group("Group 1"), new Group("Group 2"),
            new Group("Group 3"), new Group("Group 4"), new Group("Group 5")));
    // Tracks existing usernames to avoid duplicates
    static final List<String> usernames = new ArrayList<>();

    // Connection specific fields
    private final List<Group> joinedGroups = new ArrayList<>();
    private final List<Integer> earliestMessageIds = new ArrayList<>(Arrays.asList(null, null, null, null, null, null));
    private Socket socket;
    public String username;
    public DataOutputStream os;

    // Constructor
    public OpenConnection(Socket socket) throws Exception {
        this.socket = socket;
        this.os = new DataOutputStream(socket.getOutputStream());
    }

    // ---
    // CORE FUNCTIONS
    // ---

    // Implement the run() method of the Runnable interface.
    public void run() {
        try {
            processRequests();
        } catch (Exception e) {
            System.out.println(e);
        } finally {
            handleDisconnect();
        }
    }

    private void processRequests() throws Exception {
        InputStream is = socket.getInputStream();
        BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8));
        readRequestsFrom(br);
        br.close();
    }

    private void readRequestsFrom(BufferedReader br) throws Exception {
        while (true) {
            System.out.println(earliestMessageIds);
            String requestLine = br.readLine();
            if (requestLine == null)    // client disconnected
                break;                  // stop the loop
            if (requestLine.equals("")) // client sent blank line
                continue;               // ignore and move on

            // Ignore any extra headers
            String nextLine = br.readLine();
            while (isHeader(nextLine)) {
                nextLine = br.readLine();
            }

            // Parse the request and send it down the line for handling
            try {
                ParsedRequest request = new ParsedRequest(requestLine);
                handleRequest(request);
            } catch (BadRequestException e) {
                // Many methods below this point can throw a BadRequestException, this handles em all
                handleBadRequest(e);
            }
        }
    }

    // This is a large switch block that just sends the request off to the proper function
    private void handleRequest(ParsedRequest request) throws Exception {
        switch (request.path) {
            case "/messages":
                switch (request.method) {
                    case "GET":
                        String messageId = request.get("messageId");
                        if (messageId != null)
                            getMessageById(request.require("group"), messageId);
                        else
                            getMostRecentMessages(request.require("group"));
                        break;
                    case "POST":
                        addNewMessage(request.require("group"), request.require("subject"), request.require("body"));
                        break;
                    default:
                        throw new BadRequestException(request.method + " " + request.path + " does not exist");
                }
                break;
            case "/connection":
                switch (request.method) {
                    case "GET":
                        getUsersConnected(request.require("group"));
                        break;
                    case "POST":
                        addNewConnection(request.require("username"));
                        break;
                    default:
                        throw new BadRequestException(request.method + " " + request.path + " does not exist");
                }
                break;
            case "/groups":
                switch (request.method) {
                    case "GET":
                        getJoinableGroups();
                        break;
                    case "POST":
                        joinGroup(request.require("group"));
                        break;
                    case "DELETE":
                        leaveGroup(request.require("group"));
                        break;
                    default:
                        throw new BadRequestException(request.method + " " + request.path + " does not exist");
                }
                break;
            case "/mygroups":
                switch (request.method) {
                    case "GET":
                        getMyGroups();
                        break;
                    default:
                        throw new BadRequestException(request.method + " " + request.path + " does not exist");
                }
                break;
            default:
                throw new BadRequestException(request.method + " " + request.path + " does not exist");
        }
    }

    // ---
    // ENDPOINT FUNCTIONS
    // ---

    // GET /messages?group={group}&messageId={messageId}
    private void getMessageById(String groupParam, String rawMessageId) throws Exception {
        int messageId;
        try {
            messageId = Integer.valueOf(rawMessageId);
        } catch (Exception e) {
            throw new BadRequestException("Message ID must be an int");
        }

        Group group = getJoinedGroup(groupParam);
        if (earliestMessageIds.get(groups.indexOf(group)) > messageId)
            throw new BadRequestException("You do not have access to this message");
        Message message = group.getMessageById(messageId);
        if (message == null)
            throw new BadRequestException("Message ID does not exist");

        String body = "{\"message\": \"" + escapeJson(message.body) + "\"}";
        sendResponse("200 OK", "application/json", body);
    }

    // GET /messages?group={group}
    private void getMostRecentMessages(String groupParam) throws Exception {
        Group group = getJoinedGroup(groupParam);
        List<Message> messages = group.getMostRecentMessages(earliestMessageIds.get(groups.indexOf(group)));

        List<String> messageStringList = new ArrayList<>();
        for (Message message : messages)
            messageStringList.add(buildMessageJson(group, message));

        String body = "{\"messages\": [" + String.join(", ", messageStringList) + "]}";
        sendResponse("200 OK", "application/json", body);
    }

    // POST /messages?group={group}&subject={subject}&body={body}
    private void addNewMessage(String groupParam, String subject, String body) throws Exception {
        Group group = getJoinedGroup(groupParam);
        Message message = buildMessageObject(subject, body);
        group.addMessage(message);

        String responseBody = "{\"message-id\": " + message.messageId + "}";
        sendResponse("201 Created", "application/json", responseBody);
        sendNewMessageNotif(group, message);
    }

    // GET /connection?group={group}
    private void getUsersConnected(String groupParam) throws Exception {
        Group group = getJoinedGroup(groupParam);
        List<String> usernameList = group.getAllMembers();
        usernameList.replaceAll(username -> escapeJson(username));

        String body = "{\"users\": [\"" + String.join("\", \"", usernameList) + "\"]}";
        sendResponse("200 OK", "application/json", body);
    }

    // POST /connection?username={username}
    private void addNewConnection(String username) throws Exception {
        if (this.username != null)
            throw new BadRequestException("Already connected");
        if (username.length() == 0)
            throw new BadRequestException("Username must not be blank");

        synchronized (usernames) {
            if (usernames.contains(username))
                throw new BadRequestException("Username already taken");
            usernames.add(username);
        }
        this.username = username;

        // Sends response and notification
        joinGroup("0");
    }

    // GET /groups
    private void getJoinableGroups() throws Exception {
        List<String> joinableGroups = new ArrayList<>();
        for (int i = 0; i < 6; i++) {
            Group group = groups.get(i);
            if (!inGroup(group))
                joinableGroups.add(buildGroupJson(i));
        }

        String body = "{\"groups\": [" + String.join(", ", joinableGroups) + "]}";
        sendResponse("200 OK", "application/json", body);
    }

    // GET /mygroups
    private void getMyGroups() throws Exception {
        List<String> joinedGroupsOutput = new ArrayList<>();
        for (int i = 0; i < 6; i++) {
            Group group = groups.get(i);
            if (inGroup(group))
                joinedGroupsOutput.add(buildGroupJson(i));
        }

        String body = "{\"groups\": [" + String.join(", ", joinedGroupsOutput) + "]}";
        sendResponse("200 OK", "application/json", body);
    }

    // POST /groups?group={group}
    private void joinGroup(String param) throws Exception {
        Group group = getUnjoinedGroup(param);
        if (username == null)
            throw new BadRequestException("Must send POST /connection before joining a group");

        joinedGroups.add(group);
        group.addMember(this);
        earliestMessageIds.set(groups.indexOf(group), group.getSecondMostRecentMessageId());

        sendResponse("201 Created", "text/plain", "");
        sendUserConnectNotif(group);
    }

    // DELETE /groups?group={group}
    private void leaveGroup(String groupParam) throws Exception {
        Group group = getJoinedGroup(groupParam);

        joinedGroups.remove(group);
        group.removeMember(this);
        earliestMessageIds.set(groups.indexOf(group), null);

        sendResponse("204 No Content", "text/plain", "");
        sendUserDisconnectNotif(group);
    }

    // ---
    // SERVER-INITIATED NOTIFICATION FUNCTIONS
    // ---

    private void sendUserConnectNotif(Group group) {
        String body =
            "{" +
                "\"group-id\": " + groups.indexOf(group) + ", " +
                "\"username\": \"" + escapeJson(username) + "\"" +
            "}";
        notifyAllGroupMembers(group, "user-connect", body);
    }

    private void sendUserDisconnectNotif(Group group) {
        String body =
            "{" +
                "\"group-id\": " + groups.indexOf(group) + ", " +
                "\"username\": \"" + escapeJson(username) + "\"" +
            "}";
        notifyAllGroupMembers(group, "user-disconnect", body);
    }

    private void sendNewMessageNotif(Group group, Message message) {
        String body = buildMessageJson(group, message);
        notifyAllGroupMembers(group, "new-message", body);
    }

    // ---
    // CLEANUP FUNCTIONS
    // ---

    private void handleDisconnect() {
        for (Group group : joinedGroups) {
            group.removeMember(this);
            sendUserDisconnectNotif(group);
        }

        synchronized (usernames) {
            usernames.remove(username);
        }

        try {
            os.close();
            socket.close();
        } catch (Exception e) {
            System.out.println(e);
        }
    }

    // ---
    // RESPONSE SENDING HELPERS
    // ---

    // Sends response for HTTP calls
    private void sendResponse(String status, String contentType, String body) throws Exception {
       if (body.length() > 0)
            body += CRLF;
        byte[] bodyBytes = body.getBytes(StandardCharsets.UTF_8);

        String headers = "HTTP/1.0 " + status + CRLF
                + "Content-Type: " + contentType + CRLF
                + "Content-Length: " + bodyBytes.length + CRLF
                + CRLF;
        synchronized (os) {
            os.write(headers.getBytes(StandardCharsets.UTF_8));
            os.write(bodyBytes);
            os.flush();
        }
    }

    private void handleBadRequest(Exception e) throws Exception {
        String body = "{\"message\": \"" + escapeJson(e.getMessage()) + "\"}";
        sendResponse("400 Bad Request", "application/json", body);
    }

    // Sends server-initiated notification to all group members
    private static void notifyAllGroupMembers(Group group, String type, String body) {
        String notif = buildNotificationJson(type, body) + CRLF;
        synchronized (group.connections) {
            for (OpenConnection connection : group.connections) {
                sendNotification(connection.os, notif);
            }
        }
    }

    private static void sendNotification(DataOutputStream os, String notif) {
        synchronized (os) {
            try {
                os.write(notif.getBytes(StandardCharsets.UTF_8));
                os.flush();
            } catch (Exception e) {
                System.out.println(e);
            }
        }
    }

    // ---
    // GENERAL HELPER FUNCTIONS
    // ---

    private Group getJoinedGroup(String param) throws Exception {
        Group group = getGroup(param);
        if (!inGroup(group))
            throw new BadRequestException("Not in requested group");
        return group;
    }

    private Group getUnjoinedGroup(String param) throws Exception {
        Group group = getGroup(param);
        if (inGroup(group))
            throw new BadRequestException("Already in requested group");
        return group;
    }

    // Returns group object; accepts either id or name
    private static Group getGroup(String param) throws Exception {
        try {
            return getGroupById(Integer.valueOf(param));
        } catch (NumberFormatException e) { // allows BadRequestException to work its way up
            return getGroupByName(param);
        }
    }

    private static Group getGroupById(int id) throws Exception {
        if (isInvalidGroupId(id))
            throw new BadRequestException("Group does not exist");
        return groups.get(id);
    }

    private static Group getGroupByName(String name) throws Exception {
        for (Group group : groups) {
            if (isNameOfGroup(name, group))
                return group;
        }
        throw new BadRequestException("Group does not exist");
    }

    private Message buildMessageObject(String subject, String body) {
        Message message = new Message();
        message.sender = this.username;
        message.body = body;
        message.subject = subject;
        message.timestamp = Instant.now();
        return message;
    }

    private String buildMessageJson(Group group, Message message) {
        String json =
            "{" +
                "\"group-id\": " + groups.indexOf(group) + ", " +
                "\"message-id\": " + message.messageId + ", " +
                "\"sender\": \"" + escapeJson(message.sender) + "\", " +
                "\"timestamp\": \"" + formatTimestamp(message.timestamp) + "\", " +
                "\"subject\": \"" + escapeJson(message.subject) + "\"" +
            "}";
        return json;
    }

    private static String buildGroupJson(int id) {
        Group group = groups.get(id);
        String json =
            "{" +
                "\"group-id\": " + id + ", " +
                "\"name\": \"" + group.name + "\"" +
            "}";
        return json;
    }

    private static String buildNotificationJson(String type, String body) {
        String json =
            "{" +
                "\"type\": \"" + type + "\", " +
                "\"body\": " + body +
            "}";
        return json;
    }

    // Adds backslash before any escaped characters in user-inputted strings for the json responses
    private static String escapeJson(String input) {
        StringBuilder json = new StringBuilder();
        for (char c : input.toCharArray()) {
            switch (c) {
                case '"':
                    json.append("\\\"");
                    break;
                case '\\':
                    json.append("\\\\");
                    break;
                default:
                    json.append(c);
            }
        }
        return json.toString();
    }

    private static String formatTimestamp(Instant timestamp) {
        DateTimeFormatter formatter = DateTimeFormatter.ofPattern("yyyy-MM-dd | HH:mm")
                .withZone(ZoneId.systemDefault());
        return formatter.format(timestamp);
    }

    // ---
    // BOOLEAN RESPONSE HELPERS
    // ---

    private static boolean isHeader(String header) {
        return !(header == null || header.equals(""));
    }

    private boolean inGroup(Group group) {
        return joinedGroups.contains(group);
    }

    private static boolean isInvalidGroupId(int id) {
        return id < 0 || id > 5;
    }

    private static boolean isNameOfGroup(String name, Group group) {
        return group.name.equalsIgnoreCase(name);
    }
}

// ---
// Object classes
// ---

final class Message {
    public int messageId;
    public String sender;
    public Instant timestamp;
    public String subject;
    public String body;
}

final class Group {
    public String name;
    public List<OpenConnection> connections = new ArrayList<>();
    public List<Message> messages = new ArrayList<>();

    Group(String name) {
        this.name = name;
    }

    public void addMember(OpenConnection connection) {
        synchronized (connections) {
            connections.add(connection);
        }
    }

    public void removeMember(OpenConnection connection) {
        synchronized (connections) {
            connections.remove(connection);
        }
    }

    public int getSecondMostRecentMessageId() {
        synchronized (messages) {
            return Math.max(0, messages.size() - 2);
        }
    }

    public List<Message> getMostRecentMessages(int firstIndex) {
        List<Message> messageList = new ArrayList<>();
        synchronized (messages) {
            int len = messages.size();
            if (len <= 0)
                return messageList;
            for (int i = len - 1; i >= firstIndex; i--)
                messageList.add(messages.get(i));
        }
        return messageList;
    }

    public Message getMessageById(int id) {
        synchronized (messages) {
            for (Message message : messages) {
                if (message.messageId == id)
                    return message;
            }
        }
        return null;
    }

    public void addMessage(Message message) {
        synchronized (messages) {
            message.messageId = messages.size();
            messages.add(message);
        }
    }

    public List<String> getAllMembers() {
        List<String> memberList = new ArrayList<>();
        synchronized (connections) {
            for (OpenConnection connection : connections) {
                memberList.add(connection.username);
            }
        }
        return memberList;
    }
}

final class BadRequestException extends Exception {
    BadRequestException(String message) {
        super(message);
    }
}

// ---
// HELPER CLASSES
// ---

// Parses request into method, path, and params
final class ParsedRequest {
    // Output fields
    public String method;
    public String path;

    // Accessed through get() and require()
    private final Map<String, String> params = new HashMap<>();

    // Helper fields
    private final String requestLine;
    private int firstSpaceIndex, lastSpaceIndex, paramParserPos;
    private String uri;
    private String paramString;

    // Constructor
    ParsedRequest(String rawRequest) throws Exception {
        this.requestLine = rawRequest.trim();
        parseRequest(); // runs the parser at creation
    }

    // ---
    // PUBLICLY AVAILABLE FUNCTIONS
    // ---

    // Returns the value, or null if the param wasn't sent
    public String get(String key) {
        return params.get(key);
    }

    // Returns the value, or throws if missing (use for required params)
    public String require(String key) throws Exception {
        String value = params.get(key);
        if (value == null)
            throw new BadRequestException("Missing required parameter: " + key);
        return value;
    }

    // ---
    // CORE PARSER FUNCTION
    // ---

    private void parseRequest() throws Exception {
        firstSpaceIndex = requestLine.indexOf(' ');
        lastSpaceIndex = requestLine.lastIndexOf(' ');
        if (isMalformedRequest())
            throw new BadRequestException("Malformed HTTP request line. Example: \"GET /groups HTTP/1.0\"");

        setMethodAndUri();
        setPathAndParams();
    }

    private void setMethodAndUri() {
        method = requestLine.substring(0, firstSpaceIndex);
        uri = requestLine.substring(firstSpaceIndex + 1, lastSpaceIndex).trim();
    }

    private void setPathAndParams() throws Exception {
        int questionMarkIndex = uri.indexOf('?');
        if (questionMarkIndex == -1) {
            path = uri;
        } else {
            path = uri.substring(0, questionMarkIndex);
            paramString = uri.substring(questionMarkIndex + 1);
            parseParams();
        }
    }

    private void parseParams() throws Exception {
        paramParserPos = 0;
        while (paramParserPos < paramString.length()) {
            String key = readKey();
            String value = readValue();
            params.put(key, value);
        }
    }

    private String readKey() throws Exception {
        int equalSignIndex = paramString.indexOf('=', paramParserPos);
        if (equalSignIndex == -1)
            throw new BadRequestException("Param missing value or = symbol");

        String key = paramString.substring(paramParserPos, equalSignIndex);
        paramParserPos = equalSignIndex + 1;
        return key;
    }

    private String readValue() throws Exception {
        if (isQuotedValue())
            return readQuotedValue();
        else
            return readUnquotedValue();
    }

    private String readQuotedValue() throws Exception {
        StringBuilder value = new StringBuilder();

        paramParserPos++;
        boolean closed = false;
        while (nextCharExists()) {
            char c = paramString.charAt(paramParserPos);
            paramParserPos++;

            if (c == '\\' && nextCharExists()) {
                value.append(paramString.charAt(paramParserPos));
                paramParserPos++;
            } else if (c == '"') {
                closed = true;
                break;
            } else {
                value.append(c);
            }
        }

        if (!closed || missingParamSeparator())
            throw new BadRequestException("Quoted value is missing its closing quote or has extra characters after it");

        paramParserPos++;
        return value.toString();
    }

    private String readUnquotedValue() {
        StringBuilder value = new StringBuilder();

        while (nextCharExists()) {
            char c = paramString.charAt(paramParserPos);
            paramParserPos++;

            if (c == '&')
                break;
            value.append(c);
        }

        return value.toString();
    }

    // ---
    // BOOLEAN RESPONSE HELPERS
    // ---

    private boolean isMalformedRequest() {
        return hasTooFewSpaces() || isMissingHTTPVersion();
    }

    private boolean hasTooFewSpaces() {
        return lastSpaceIndex <= firstSpaceIndex;
    }

    private boolean isMissingHTTPVersion() {
        return !requestLine.substring(lastSpaceIndex + 1).startsWith("HTTP/");
    }

    private boolean nextCharExists() {
        return paramParserPos < paramString.length();
    }

    private boolean isQuotedValue() {
        return nextCharExists() && paramString.charAt(paramParserPos) == '"';
    }

    private boolean missingParamSeparator() {
        return nextCharExists() && paramString.charAt(paramParserPos) != '&';
    }
}