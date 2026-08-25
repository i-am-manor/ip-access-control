import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlencode, urlparse, parse_qs
from urllib.request import Request, urlopen
import psycopg


DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "mydatabase")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres")


counrty = {}
ip = {}


def get_connection():
    return psycopg.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD
    )


def load_countries():
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                'SELECT "Country_Name", "Country_Status" FROM "Country"'
            )

            for country_name, country_status in cursor.fetchall():
                counrty[country_name.strip()] = country_status.strip()


def load_ips():
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                '''
                SELECT c."Country_Name", i."IP"
                FROM "Country" AS c
                INNER JOIN "IP" AS i ON c."Country_ID" = i."Country_ID"
                '''
            )

            for country_name, ip_address in cursor.fetchall():
                country_name = country_name.strip()
                ip_address = ip_address.strip()

                if country_name not in ip:
                    ip[country_name] = set()

                ip[country_name].add(ip_address)


# def get_country_from_ip(ip_address):
#     url = "https://ipify.ir/"
#     parameters = urlencode({"ip": ip_address})
#     request = Request(
#         f"{url}?{parameters}",
#         headers={"User-Agent": "IP-Access-Control/1.0"}
#     )

#     with urlopen(request, timeout=10) as response:
#         data = json.loads(response.read().decode("utf-8"))

#     return data["country"]


def get_country_from_ip(ip_address):
    url = f"https://countries.dev/ip/{ip_address}"

    request = Request(
        url, headers={"User-Agent": "IP-Access-Control/1.0"}
    )

    with urlopen(request, timeout=10) as response:
        data = json.loads(response.read().decode("utf-8"))

    country = data.get("country")
    if not country or not country.get("name"):
        raise ValueError(f"Country not found for IP: {ip_address}")

    return country["name"]


def check_access(country_name, requester_ip):
    if country_name not in counrty:
        return False

    country_status = counrty[country_name]

    if country_status == "Open" and country_name not in ip:
        return True
    elif country_status == "Ban" and country_name not in ip:
        return False

    requester_ip_is_registered = requester_ip in ip[country_name]

    if country_status == "Open" and not requester_ip_is_registered:
        return True
    elif country_status == "Open" and requester_ip_is_registered:
        return False

    if country_status == "Ban" and not requester_ip_is_registered:
        return False
    elif country_status == "Ban" and requester_ip_is_registered:
        return True

    return False


class RequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        actual_ip = self.client_address[0]

        query_parameters = parse_qs(urlparse(self.path).query)
        test_ip = query_parameters.get("test_ip", [None])[0]

        if test_ip:
            requester_ip = test_ip
            print(f"Actual requester IP: {actual_ip}")
            print(f"Testing IP: {requester_ip}")
        else:
            requester_ip = actual_ip
            print(f"Requester IP: {requester_ip}")

        try:
            country_name = get_country_from_ip(requester_ip)
            print(f"Country: {country_name}")
            allowed = check_access(country_name, requester_ip)

            if allowed:
                response = {"output": "You are welcome."}
                self.send_response(200)
            else:
                response = {"output": "You are not allowed to enter."}
                self.send_response(403)

        except Exception as error:
            print(f"Error: {error}")
            response = {"output": "You are not allowed to enter."}
            self.send_response(403)

        response_bytes = json.dumps(response).encode("utf-8")

        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response_bytes)))
        self.end_headers()

        self.wfile.write(response_bytes)


def main():
    load_countries()
    load_ips()

    server = HTTPServer(("0.0.0.0", 8000), RequestHandler)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == "__main__":
    main()