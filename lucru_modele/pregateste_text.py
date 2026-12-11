"""Lucrarea 1 (mandatul 07 §2.1): mediul separat pentru modelele de text, pe procesor (ONNX), fără PyTorch."""
from _comun import creeaza_mediu, log

creeaza_mediu("text", [["onnxruntime==1.20.1", "tokenizers==0.21.0", "huggingface_hub==0.27.0", "numpy==1.26.4", "psutil"]])
log("mediul text e gata")
