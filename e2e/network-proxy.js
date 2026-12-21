import http from "node:http";

const server = http.createServer((request, response) => {
  response.writeHead(request.url === "/health" ? 200 : 403);
  response.end();
});

server.on("connect", (_request, socket) => {
  socket.end("HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n");
});

server.listen(5188, "127.0.0.1");
