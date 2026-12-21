/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 John Knipper
 *
 * Serve the embedded capability check once on guest loopback. A page at
 * the host gateway is an insecure origin and would hide the EME API.
 */
#include <proto/exec.h>
#include <proto/socket.h>
#include <sys/types.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <string.h>
#include "media-page.h"

struct Library *SocketBase;

static int readable(int fd, int seconds)
{
    fd_set readers;
    struct timeval limit = {seconds, 0};

    if (fd < 0 || fd >= FD_SETSIZE) return 0;
    FD_ZERO(&readers);
    FD_SET(fd, &readers);
    return WaitSelect(fd + 1, &readers, NULL, NULL, &limit, NULL) == 1;
}

static int respond(int client)
{
    char request[8192];
    unsigned have = 0, sent = 0;
    do {
        if (have == sizeof(request) - 1 || !readable(client, 5)) return 10;
        int n = recv(client, request + have, sizeof(request) - 1 - have, 0);
        if (n <= 0) return 10;
        have += n;
        request[have] = 0;
    } while (!strstr(request, "\r\n\r\n"));
    if (strncmp(request, "GET / HTTP/", 11)) return 10;

    while (sent < sizeof(reply) - 1) {
        int n = send(client, reply + sent, sizeof(reply) - 1 - sent, 0);
        if (n <= 0) return 10;
        sent += n;
    }
    return 0;
}

int main(void)
{
    SocketBase = OpenLibrary((CONST_STRPTR)"bsdsocket.library", 3);
    if (!SocketBase) return 20;
    int result = 10;
    int server = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in addr = {0};
    addr.sin_len = sizeof(addr);
    addr.sin_family = AF_INET;
    addr.sin_port = htons(19858);
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (server >= 0 && !bind(server, (struct sockaddr *)&addr, sizeof(addr)) &&
        !listen(server, 1) && readable(server, 60)) {
        int client = accept(server, NULL, NULL);
        if (client >= 0) {
            result = respond(client);
            CloseSocket(client);
        }
    }
    if (server >= 0) CloseSocket(server);
    CloseLibrary(SocketBase);
    return result;
}
