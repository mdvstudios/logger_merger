# MF4 CAN1 e CAN2 merger

Script in python per la concatenazione di più file mp4 tramite l'utilizzo dei due file can1.dbc e can2.dbc

## Problema risolto
Quando si uniscono più file `.mf4` acquisiti in momenti diversi o con fusi orari/uptime non allineati, la concatenazione standard può generare timestamp non monotoni (salti all'indietro nel tempo) o conflitti tra canali omonimi su bus diversi. Questo tool:
1. Decodifica singolarmente ogni file grezzo utilizzando i DBC di **CAN 1** e **CAN 2**.
2. Riordina i campioni ed elimina eventuali timestamp duplicati o fuori sequenza.
3. Normalizza l'asse temporale di ciascun file partendo da `0.0s` e li accoda in sequenza continua (`+10 ms` tra un log e il successivo).


## Requisiti e Librerie

### Prerequisiti
* **Python 3.10+** (testato su Python 3.14)
* **tkinter** (incluso nell'installazione standard di Python su Windows; su Linux installabile tramite `sudo apt install python3-tk`)

### Librerie esterne

```bash
pip install asammdf numpy
