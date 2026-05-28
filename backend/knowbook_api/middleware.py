from django.http import JsonResponse


def cors_middleware(get_response):
    def middleware(request):
        if request.method == "OPTIONS":
            response = JsonResponse({"ok": True})
            response["Access-Control-Allow-Origin"] = request.headers.get("Origin", "*")
            response["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response["Access-Control-Allow-Headers"] = "Content-Type, Accept"
            response["Access-Control-Max-Age"] = "86400"
            return response

        response = get_response(request)
        origin = request.headers.get("Origin", "")
        if origin:
            response["Access-Control-Allow-Origin"] = origin
        else:
            response["Access-Control-Allow-Origin"] = "*"
        response["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response["Access-Control-Allow-Headers"] = "Content-Type, Accept"
        response["Vary"] = "Origin"
        return response

    return middleware
