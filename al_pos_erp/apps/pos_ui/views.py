"""Views for Desktop UI, Lightweight Local Mobile Web App, and Kiosk/TV/KDS/Token Displays."""

from django.shortcuts import render


def index(request):
    return render(request, "pos_ui/index.html")


def mobile_app(request):
    return render(request, "pos_ui/mobile.html")


def display_screen(request, screen_type: str):
    return render(request, "pos_ui/display.html", {"screen_type": screen_type})
