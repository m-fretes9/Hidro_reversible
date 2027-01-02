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

Para ensayar el distribuidor en **Bloques**, seleccioná generación, 18 m³/s y τ = 2 s. Conservá los dos eventos del ejemplo y ejecutá 10 s. Cambiá a 22 m³/s y avanzá otros 10 s. La nueva línea `10 consigna 22` mantiene el equilibrio inicial y sustituye la consigna desde el segundo 10. En el segundo 12, el caudal efectivo es 20,528 m³/s. Mové la muestra común para consultarlo en **Curvas** y **Unidad 3D** o descargá el CSV. En 3D también podés enviar el siguiente cambio. El reloj confirmado fija el instante de la orden aunque estés mirando una muestra anterior.

Reiniciá el reloj para cambiar τ o el modo. Al reiniciar se conservan las órdenes del editor para poder repetirlas. Revisalas antes de cambiar de modo. El valor predeterminado τ = 0 conserva los escalones ideales. El [retardo opcional](docs/ecuaciones.md#consignas-y-respuesta-del-distribuidor) representa un actuador equivalente a salto fijo. El bombeo de velocidad fija queda fuera de este control.

En **Despacho**, elegí 01:45 en el programa original y simulá el intervalo. **Curvas → Bombeo · Liu** muestra la comparación con el rodete B y la comprobación de cuatro marcadores reservados. En **Editar programa, rampas y embalses**, elegí Rampas de generación y evaluá el perfil. Para recorrerlo por segundo, pasá directamente de Despacho a **Unidad 3D**. Desde Curvas o Maniobras se representa la muestra de la simulación seleccionada. Con **Ver este segundo en las curvas** podés iniciar el ensayo eléctrico desde la muestra elegida. Si dejás vacío el segundo en Despacho, se usa el punto equivalente en servicio.

Para comparar el bombeo original con una conducción hipotética, activá **Calcular por intersección bomba–conducción** en el editor del programa. Dejá el bombeo sin consigna y evaluá de nuevo. Con 7500 m de longitud, 3 m de diámetro y factor de Darcy 0,02, a las 01:45 se obtienen −29,748 m³/s y 346,837 m. **Curvas → P–Q · Colina · H–Q** muestra el cruce y **Bombeo · Liu** permite revisar los coeficientes. La coincidencia inicial se debe a que se usa el propio corte a 13° para resolver el caudal. Los [supuestos y límites del ensayo](docs/ecuaciones.md#intersección-de-bomba-y-conducción) impiden inferir el rendimiento de una planta real.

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

## Comparar las pérdidas de carga

En **Despacho**, elegí **Rampas de generación** y activá la intersección bomba–conducción con los valores del ejemplo. Evaluá primero con la tubería solo en bombeo y después con **Usar la misma tubería al generar**. El programa entrega 291,17 y 257,25 MWh eléctricos respectivamente. La diferencia de 33,92 MWh resulta de la fricción de la conducción hipotética durante el turbinado. En ambos casos se consumen 233,27 MWh y los volúmenes finales coinciden.

Elegí las 18:00 y el segundo 150 para ver 27,75 m³/s y 260,84 m en las curvas y la vista 3D. Si omitís el segundo se muestra un punto equivalente que conserva la energía del intervalo. El desplegable de comprobación usa datos de otra central y deja intactos los parámetros del programa.

En el perfil de rampas, si el bombeo termina a las 02:00, el primer punto de generación puede fijarse a partir de las 02:30. Así quedan 15 minutos de parada antes de que comience la rampa de arranque.

## Prueba opcional del despacho en el navegador

Con el servidor local activo en el puerto 3000, ejecutá en otra terminal del entorno virtual los siguientes comandos. Playwright se usa solo en desarrollo.

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/browser_dispatch.py
```

La prueba recorre el caso original de las 01:45, el bombeo con conducción, los errores de rama, el CSV y un segundo de una rampa recortada en escritorio y móvil.
