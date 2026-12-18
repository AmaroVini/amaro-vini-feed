AMARO VINI – GOOGLE MERCHANT CENTER FEED

Deze repository haalt dagelijks productgegevens op van de openbare Amaro Vini-categoriepagina's en bouwt docs/google-shopping.xml.

GitHub instellen:
1. Maak een repository aan met de naam amaro-vini-feed.
2. Upload alle bestanden en mappen uit deze map naar de hoofdmap van de repository.
3. Ga naar Settings > Pages.
4. Kies bij Build and deployment: Deploy from a branch.
5. Kies Branch: main en folder: /docs. Klik Save.
6. Ga naar Actions en activeer workflows als GitHub daarom vraagt.
7. Open Actions > Update Google Shopping feed > Run workflow om de eerste run meteen te starten.
8. Controleer of docs/google-shopping.xml is aangemaakt.
9. De vaste feed-URL wordt: https://amarovini.github.io/amaro-vini-feed/google-shopping.xml
   (Als je GitHub-gebruikersnaam anders gespeld is, vervang 'amarovini' door de exacte username.)
10. Voeg die URL in Merchant Center toe als geplande feed. Laat Google dagelijks ophalen.

BELANGRIJK:
- Eerst controleren of de workflow succesvol draait en of de XML voldoende producten bevat.
- GitHub Pages kan enkele minuten nodig hebben om de URL te publiceren.
- De scraper gebruikt de publieke Webhero categoriepagina's en hun ingebedde product JSON. Als Webhero de pagina-opbouw wijzigt, kan de scraper aanpassing nodig hebben.
