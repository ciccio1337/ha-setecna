"""Modello del sistema Setecna REG, indipendente da Home Assistant.

- codec:       codifica/decodifica dei valori grezzi del portale (int16, decimi, enum…)
- descriptors: nomi di zone, circuiti, orologi e deumidificatori (*_DESCR)
- system:      SystemView, cosa è configurato sull'impianto e in che stagione si trova
- circuits:    circuiti di mandata e curve climatiche (con grafico SVG)
- clocks:      orologi settimanali e calendario stagionale
- catalog:     quali parametri diventano entità, con nome, tipo e codec

Nessun modulo qui importa homeassistant: tutto è testabile con un dizionario di valori.
"""
