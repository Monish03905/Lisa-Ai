import requests
import urllib.parse

from config import WEATHER_API_KEY
from backend.skills.browser import web_search_query


def web_search(query: str) -> str:
    if not query:
        return 'No search query provided.'
    return web_search_query(query)


def get_news_headlines():
    try:
        response = requests.get('https://www.reddit.com/r/news/top.json?limit=5', headers={'User-Agent': 'Lisa/1.0'})
        response.raise_for_status()
        headlines = [item['data']['title'] for item in response.json()['data']['children']]
        return headlines[:5]
    except Exception:
        return [
            'No headlines available right now.',
            'Check your connection or API settings.',
        ]


def get_weather_summary(location: str = 'New York') -> str:
    if not WEATHER_API_KEY:
        # Fallback to wttr.in if no API key
        try:
            response = requests.get(f'https://wttr.in/{urllib.parse.quote_plus(location)}?format=%l:+%C+%t+%w', timeout=15)
            response.raise_for_status()
            return response.text.strip()
        except Exception:
            return 'Unable to retrieve live weather at this time.'
    
    try:
        # Use OpenWeatherMap API for better accuracy
        url = f'https://api.openweathermap.org/data/2.5/weather?q={urllib.parse.quote_plus(location)}&appid={WEATHER_API_KEY}&units=metric'
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        data = response.json()
        
        if 'main' in data and 'weather' in data:
            temp = data['main']['temp']
            description = data['weather'][0]['main']
            feels_like = data['main']['feels_like']
            humidity = data['main']['humidity']
            wind_speed = data['wind']['speed']
            
            return f"{location}: {description}, {temp}°C (feels like {feels_like}°C), Humidity: {humidity}%, Wind: {wind_speed} m/s"
        else:
            return 'Unable to parse weather data.'
    except requests.exceptions.HTTPError as e:
        if response.status_code == 404:
            return f'Location "{location}" not found. Please try a different location.'
        else:
            return f'Weather API error: {response.status_code}'
    except Exception:
        return 'Unable to retrieve live weather at this time.'
