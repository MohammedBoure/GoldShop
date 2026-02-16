import requests
from bs4 import BeautifulSoup

url = "https://carcost.cc/exchange_rate.php"
response = requests.get(url)
soup = BeautifulSoup(response.text, 'html.parser')

print("الأسعار من carcost.cc:\n")

sections = soup.find_all(['h2', 'h3'])  
current_section = ""

for element in soup.find_all(['h2', 'h3', 'table']):
    if element.name in ['h2', 'h3']:
        current_section = element.get_text(strip=True)
        print(f"\n--- {current_section} ---")
    elif element.name == 'table':
        rows = element.find_all('tr')
        for row in rows:
            tds = row.find_all(['td', 'th'])
            if len(tds) >= 2:
                currency = tds[0].get_text(strip=True)
                rate = tds[1].get_text(strip=True)
                print(f"{currency}: {rate}")