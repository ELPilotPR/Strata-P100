# Strata P100 — Qwen4 por terminal, Windows

Fork local de **Strata v0.2.28** (`e654c31512de7dce66cd767c210ffb28d8e26fb9`). Usa el servidor/tokenizador de Strata y puede probar el motor instalado o un binario Pascal de Scream-P100. No reemplaza tu Strata Desktop, no descarga pesos y no abre un puerto a la red. Contexto por defecto: 32.768. Texto, una solicitud concurrente.

```bat
strata-p100.cmd plan --backend scream --mtp
strata-p100.cmd serve --backend scream --mtp --gpu 0,1
strata-p100.cmd bench --backend scream --mtp --gpu 0,1
```

API: `http://127.0.0.1:18777/v1`. Modelo: `qwen4-35b-a3b-ud-q4_k_xl`. `Ctrl+C` termina la instancia. `--out` permite elegir un directorio de salida nuevo. Cada instancia escribe su propia configuración, registro de procesos y logs, y no intenta cerrar motores de otras instalaciones. `serve` y `bench` rechazan GPU ya ocupadas. `serve` no requiere clave en loopback; `bench` crea una clave temporal y valida PID, puerto, modelo e identidad del servidor. No se inicia el gateway original.

Este checkout tiene su propia copia del runtime en `runtime\python`; el código no depende de que la GUI esté abierta. El backend `scream` no usa el JSON de instalación de Strata Desktop: solo necesita los GGUF y el tokenizador (`--model` y `--tokenizer`). `stock` sí lee el JSON y ejecuta el binario oficial instalado.

Si CUDA 12.9 se instaló fuera de su ruta estándar y el ejecutable no encuentra las DLL, añade `--cuda-bin "X:\ruta\a\CUDA\v12.9\bin"`. No hace falta cambiar el `PATH` global.

## Backend Scream-P100

El perfil `scream` usa **exactamente dos P100**: `--gpu 0,1` en este equipo (PCIe 3.0 ×16 y ×8). No se puede usar `--gpu 0,1,2`: el código de Qwen4 divide 16 cabezas entre todas las tarjetas y no admite un reparto uniforme entre tres. La tercera no se usa en este backend; sí en el reparto por capas del backend `stock`.

```bat
strata-p100.cmd serve --backend stock --mtp --gpu 1,2,0 --env STRATA_Q8_SM60=1
```

La línea anterior selecciona el respaldo con **las tres GPU**, usando el kernel Q8 de Pascal del motor original. Quita `--env STRATA_Q8_SM60=1` si quieres el comportamiento de referencia.

Scream usa los GGUF originales de dos shards, no `trunk40.gguf`. El parámetro `--mtp` activa su perfil de 4 borradores y lookup de hasta 15; sin ese parámetro hace una propuesta MTP y no usa lookup. No equivale al MTP desactivado de stock. No se valida visión en este proyecto.

## Compilación

Esta rama experimental usa los directorios hermanos `Scream-DFlash2` y `deps/llama.cpp`. El motor está fijado a `d7411d7fff6f81a71e881beb6b840a25a0eaba80`; las cabeceras de `llama.cpp` a `3cf03257f219afbe7334045ff7c6a06ac68c627d`. No ejecutes el `setup.sh` original: esta integración reutiliza los GGUF y el tokenizador locales.

Desde un checkout limpio de Scream en esa revisión, aplica el port con `git -C ..\Scream-DFlash2 apply ..\strata-dflash2\pascal\scream-windows.patch`. No lo apliques de nuevo si `engine/src/host_io.hpp` ya existe.

```bat
pascal\build-scream-win.cmd
```

Requiere Build Tools C++ x64 con CMake y Ninja, y CUDA 12.x con `CUDA_PATH` (en este equipo: 12.9.41). Produce `..\build-scream-dflash2\split\strata-split-2.exe` con SM 6.0, geometría `q35`, host ring y 96 filas por trabajo de prefill. Ejecuta una sola compilación por directorio; `p100_moe.cu` y `kernels_p2.cu` pueden tardar varios minutos sin sacar nada al log. `pascal/tcc_probe.cpp` prueba escritura y espera sobre un indicador ya satisfecho en cada tarjeta por separado; no prueba visibilidad entre tarjetas. El contador `cache` del stager en Windows mide bytes de lecturas mapeadas, no aciertos de caché.

## Prueba de DFlash 2

Coloca `dflash2-Qwen4-35B-A3B-Q8_0.gguf` (431.124.512 bytes, SHA-256 `1e439e77bc50babc765e0797434f5b30856005e05d64ad2ce21759bc5409704a`, repositorio Hugging Face `foobarbif/Qwen4-35B-A3B-DFlash2-GGUF`) en `runtime\`. DFlash 2 está apagado salvo con `--dflash2 runtime\dflash2-Qwen4-35B-A3B-Q8_0.gguf --mtp`.

Desde esta carpeta, ejecuta `python -B pascal\run_dflash_ab.py` con Python 3.12 o posterior para comparar apagado/encendido/encendido/apagado. Usa las GPU 0 y 1 (×16 y ×8), sin cambiar los relojes ni potencia. El directorio `..\results` debe existir y `..\results\dflash2-ab` debe estar libre. Ahí quedan los logs y respuestas por solicitud; se comprueban paridad exacta, uso del borrador y actividad de las tarjetas. No se ejecuta código generado.

## Cómo leer los resultados

`..\results\RESULTADOS.md` resume las mediciones y `..\results\` conserva los JSON por solicitud y logs. Se excluye el calentamiento. Las tres solicitudes cortas exigen 256 tokens; las tres largas leen unos 5.000 tokens y recuperan una clave exacta. `--long-records 640` alarga cada una a unos 16.000 tokens. Las dos ediciones comprueban el texto, sin ejecutar la salida del modelo. Se usan solo tiempos de la propia respuesta; las muestras inválidas quedan en el JSON con su motivo, no cuentan en las medianas y la ejecución devuelve error. El máximo del autor en ediciones de código no es una predicción para respuestas nuevas; Megla123 usa una topología, potencia y perfil distintos.

## Créditos y licencias

- **Contacto del fork para Windows:** [@ELPilotAI](https://x.com/ELPilotAI).
- **Megla123 y los colaboradores de [Scream-P100](https://github.com/Megla123/Scream-P100)**: motor optimizado para Tesla P100. **Keoian** [integró DFlash 2 en Scream](https://github.com/Megla123/Scream-P100/commit/d7411d7fff6f81a71e881beb6b840a25a0eaba80). Este trabajo adapta su motor a Windows y lo conecta con Strata; no se atribuye las optimizaciones originales.
- **Niko1221 y los colaboradores de [Strata](https://github.com/Niko1221/Strata)**: servidor, interfaz y base del motor. **John Fink y sFNX**: motor del que deriva el reparto tensorial de Strata. El borrador DFlash 2 se atribuye a **RadixArk**; el GGUF de esta prueba, a **foobarbif**.

Se conservan los avisos originales en [`pascal/licenses`](licenses/). No se redistribuyen pesos ni se incluye un binario del motor en el repositorio.
