import os
import re
import glob
import subprocess
import numpy as np
import tkinter as tk
from tkinter import filedialog
from asammdf import MDF, Signal

root = tk.Tk()
root.withdraw()
root.attributes("-topmost", True)

#seleziona la cartella con i file di log
folder_path = filedialog.askdirectory(title="Seleziona la cartella con i file MF4 grezzi")
if not folder_path:
    print("Operazione annullata.")
    exit()

#seleziona il file can1.dbc
dbc_can1 = filedialog.askopenfilename(
    title="Seleziona il file DBC per CAN 1",
    filetypes=[("DBC files", "*.dbc"), ("All files", "*.*")]
)
if not dbc_can1:
    print("Operazione annullata.")
    exit()

#seleziona il file can2.dbc
dbc_can2 = filedialog.askopenfilename(
    title="Seleziona il file DBC per CAN 2",
    filetypes=[("DBC files", "*.dbc"), ("All files", "*.*")]
)
if not dbc_can2:
    print("Operazione annullata.")
    exit()

#serve per estrarre la data sodi non segue l'ordine alfabetico ma quello cronologico
def estrai_timestamp_nome(filepath):
    name = os.path.basename(filepath)
    match = re.search(r"(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})", name)
    return (0, match.group(1), name) if match else (1, name, name)

files = sorted(glob.glob(os.path.join(folder_path, "*.mf4")), key=estrai_timestamp_nome)
output_filename = "bus-logged.mf4"
output_path = os.path.join(folder_path, output_filename)
files = [f for f in files if os.path.basename(f) != output_filename]

if not files:
    print("Nessun file .mf4 trovato nella cartella.")
    exit()

print(f"Trovati {len(files)} file. Avvio decodifica")

database_files = {
    "CAN": [
        (dbc_can1, 1),
        (dbc_can2, 2),
    ]
}

merged_channels = {}
global_time_offset = 0.0

for i, f in enumerate(files):
    print(f"[{i+1}/{len(files)}] Decodifica CAN1+CAN2: {os.path.basename(f)}")
    raw_mdf = MDF(f)
    
    decoded_mdf = raw_mdf.extract_bus_logging(database_files=database_files)
    raw_mdf.close()

    file_min_ts = float("inf")
    file_max_ts = 0.0
    file_signals = {}

    for grp_idx, grp in enumerate(decoded_mdf.groups):
        cg = getattr(grp, "channel_group", None)
        acq_name = getattr(cg, "acq_name", "") or ""
        comment = getattr(cg, "comment", "") or ""
        
        # Ricava l'etichetta completa del gruppo (es. "CAN1 - message StatusWordRR 0x...")
        group_label = comment.strip() or acq_name.strip() or f"Group_{grp_idx}"

        for ch_idx, ch in enumerate(grp.channels):
            if ch.channel_type == 2 or ch.name == "time":
                continue

            sig = decoded_mdf.get(group=grp_idx, index=ch_idx, raw=True)
            if len(sig.timestamps) == 0:
                continue

            sort_idx = np.argsort(sig.timestamps)
            ts_sorted = sig.timestamps[sort_idx]
            samples_sorted = sig.samples[sort_idx]

            unique_ts, unique_idx = np.unique(ts_sorted, return_index=True)
            clean_samples = samples_sorted[unique_idx]

            if len(unique_ts) > 0:
                file_min_ts = min(file_min_ts, float(unique_ts[0]))
                file_max_ts = max(file_max_ts, float(unique_ts[-1]))

                unique_key = f"{group_label}::{sig.name}"
                if unique_key in file_signals:
                    unique_key = f"{unique_key}_g{grp_idx}"

                file_signals[unique_key] = (
                    unique_ts,
                    clean_samples,
                    sig.name,
                    sig.unit,
                    acq_name.strip(),
                    group_label,
                    sig.conversion
                )

    decoded_mdf.close()

    if not file_signals:
        print(f"Nessun segnale estratto da {os.path.basename(f)}.")
        continue

    file_duration = file_max_ts - file_min_ts
    for unique_key, (ts, samples, orig_name, unit, acq_name, group_label, conv) in file_signals.items():
        shifted_ts = (ts - file_min_ts) + global_time_offset
        if unique_key not in merged_channels:
            merged_channels[unique_key] = {
                "ts": [],
                "samples": [],
                "orig_name": orig_name,
                "unit": unit,
                "acq_name": acq_name,
                "group_label": group_label,
                "conversion": conv
            }
        merged_channels[unique_key]["ts"].append(shifted_ts)
        merged_channels[unique_key]["samples"].append(samples)

    global_time_offset += file_duration + 0.01

if not merged_channels:
    print("Errore: nessun segnale estratto da nessun file.")
    exit()

print("Creazione del file MF4 finale...")
final_mdf = MDF()

signals_by_group = {}
for unique_key, data in merged_channels.items():
    full_ts = np.concatenate(data["ts"])
    full_samples = np.concatenate(data["samples"])

    valid_mask = np.concatenate(([True], np.diff(full_ts) > 0))
    clean_samples = full_samples[valid_mask]
    clean_ts = full_ts[valid_mask]

    if clean_samples.dtype.kind == "U":
        clean_samples = np.char.encode(clean_samples, "utf-8")

    sig = Signal(
        samples=clean_samples,
        timestamps=clean_ts,
        name=data["orig_name"],
        unit=data["unit"],
        conversion=data["conversion"]
    )

    grp_key = (data["acq_name"], data["group_label"])
    signals_by_group.setdefault(grp_key, []).append(sig)

for (acq_name, group_label), sig_list in signals_by_group.items():
    final_mdf.append(
        sig_list,
        acq_name=acq_name or group_label,
        comment=group_label
    )

#il comando compression=2 serve per aggiunge la compressio che non mi ricordo come si chiama
final_mdf.save(output_path, compression=2, overwrite=True)
final_mdf.close()

print(f"Fatto! File salvato in: {output_path}")
if os.name == "nt":
    os.startfile(folder_path)
else:
    subprocess.Popen(["xdg-open", folder_path])
