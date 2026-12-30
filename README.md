# Simulador hidroeléctrico reversible

Primera implementación del TCC *Modelagem e Simulação de uma Unidade Hidrelétrica Reversível em Diferentes Modos de Operação*. Simula una unidad síncrona de velocidad fija en generación, bombeo y compensación síncrona, conectada a una red equivalente de Thévenin.

## Ejecutar

Requiere Python 3.12. Desde la raíz del proyecto:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python server.py
```

Abre <http://127.0.0.1:3000>. Selecciona un modo y una perturbación. Las secciones Generador, Bomba-turbina y Red permiten editar los parámetros de la simulación. Potencia activa, potencia reactiva, velocidad y tensión terminal aparecen a la vez. Los gráficos comparten el eje temporal, el instante del escalón y la lectura del cursor. La sección Variables adicionales contiene excitación, ángulo, caudal y corriente. El CSV conserva todas las series.

```sh
python -m unittest discover -s tests -v
node --check web/app.js
```

## Recorridos reproducibles

En **Simulación**, elegí una magnitud de caudal en m³/s o recuperá la referencia del modo. **Bloques** permite acumular eventos eléctricos e hidráulicos desde el equilibrio sincronizado. **Maniobras** parte de reposo y usa el mismo eje en una secuencia mecánica de arranque, inversión y parada. Tres avances de 180 s completan el ejemplo. Las líneas de órdenes admiten segundo, modo y caudal opcional. Una nueva consigna durante el servicio cambia la carga. Al cambiar H puede ser necesario espaciar las órdenes.

En **Despacho**, elegí 01:45 en el programa original y simulá el intervalo. **Curvas → Bombeo · Liu** muestra la comparación con el rodete B y la comprobación de cuatro marcadores reservados. En **Editar programa, rampas y embalses**, elegí Rampas de generación y evaluá el perfil. Para recorrerlo por segundo, pasá directamente de Despacho a **Unidad 3D**. Desde Curvas o Maniobras se representa la muestra de la simulación seleccionada. El caudal de bombeo sigue siendo ilustrativo.

## Punto de partida

| Modo | Referencia activa inicial | Caudal |
| --- | ---: | --- |
| Generación | +100 MW | Hacia el embalse inferior |
| Bombeo | −120 MW | Hacia el embalse superior |
| Compensación síncrona | −1 MW | Nulo |

El valor de bombeo deja margen para potencia reactiva en la unidad de 125 MVA. La interfaz señala si el transitorio supera 125 MVA o 1 pu de corriente. Las pruebas cubren los puntos iniciales, el signo de las respuestas hidráulicas, el soporte de reactivos, las entradas inválidas y el refinamiento del integrador en ocho escenarios.

- [Ecuaciones ejecutadas](docs/ecuaciones.md)
- [Hipótesis y fuentes](docs/modelo.md)
- [Modelo Python](model.py)
- [Interfaz HTML, CSS y JavaScript](web/)
