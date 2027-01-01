# Modelo y fuentes

## Formulación

El estado es (δ, ω, E). El ángulo eléctrico δ se mide respecto de la fuente equivalente, ω se expresa en pu de velocidad síncrona nominal y E es la magnitud de la fuerza electromotriz interna. La inyección positiva indica entrega de potencia a la red.

- **Conversión hidráulica.** En generación Pₕ = ηₜρghq. En bombeo Pₕ = ρghq/ηᵦ, con caudal q negativo. En compensación síncrona q = 0. La altura efectiva h es constante y el caudal se prescribe antes y después del escalón. La hipótesis limita el alcance a estudios de segundos con un punto de trabajo dado.
- **Circuito eléctrico.** I = (Eeʲᵟ − Vg) / [j(Xm + Xg)] y Vt = Vg + jXgI. La potencia compleja de salida se calcula como Vt I*. En el equivalente sin resistencia, la potencia activa terminal coincide con la electromagnética.
- **Eje.** En pu, dδ/dt = 2πf₀(ω − ωg) y 2H dω/dt = (Pₕ − Pe)/ω − T₀ − D(ω − ωg), con ωg = fg/f₀ y T₀ igual a la pérdida mecánica en pu a velocidad nominal. La tensión y frecuencia de red se prescriben. Formular el ángulo respecto a la fuente incorpora la evolución de su fase.
- **Excitación.** dE/dt = (Ecomando − E)/Tₐ. El comando limita E₀ + Kₐ(1 − |Vt|). E₀ se obtiene al inicializar cada modo. Este estado escalar aproxima la FEM y la respuesta del regulador.
- **Inicialización e integración.** Se resuelve P = P objetivo y |Vt| = 1 con `scipy.optimize.root`. Se comprueba el residuo de las restricciones. `solve_ivp` comienza en el instante del escalón sobre el equilibrio, con RK45, tolerancias 10⁻⁶ y 10⁻⁸ y paso máximo de 0,05 s. La pérdida de sincronismo se aproxima con la primera llegada a |δ| = 180°.

## Parámetros

| Parámetro | Valor inicial | Procedencia |
| --- | --- | --- |
| Potencia aparente y tensión base | 125 MVA y 18 kV | Sandia, sección 2.1 |
| Frecuencia nominal | 60 Hz | Hipótesis del caso |
| Potencia activa en generación | +100 MW | Sandia, sección 2.2 |
| Potencia activa en bombeo | −120 MW | Adaptación de los −125 MW de Sandia, sección 2.3, para admitir Q sin rebasar la base de 125 MVA al inicio |
| Inercia y pérdida en vacío | 3,5 s y 1 MW | Órdenes de magnitud de Oven Mountain, apéndice A §3.3 y apéndice B §4.2 |
| Altura y rendimientos | 300 m, 90 % en generación, 88 % en bombeo | Hipótesis ilustrativas |
| Reactancias de máquina y red | 0,35 y 0,20 pu | Hipótesis ilustrativas |
| Amortiguamiento, ganancia y constante del AVR | 10 pu, 15 pu/pu y 0,30 s | Valores ilustrativos elegidos para obtener una respuesta local amortiguada en el caso base |
| Límites de excitación | 0,50–1,80 pu | Hipótesis ilustrativas |

El formulario permite editar la inercia, las reactancias de máquina y red, la ganancia y constante de tiempo del AVR, el salto efectivo y las eficiencias hidráulicas. Los intervalos de la interfaz delimitan el caso exploratorio. El servidor valida los mismos intervalos. Las bases de 125 MVA y 18 kV y la frecuencia de 60 Hz se mantienen fijas para estos ensayos. El punto de partida sigue definido por la potencia activa del modo. Al cambiar el salto o la eficiencia se recalcula el caudal de equilibrio para sostener esa potencia. La reactancia de máquina y el AVR modifican la respuesta eléctrica. Los rendimientos editables son constantes de cada corrida.

La prueba numérica compara las series sobre los mismos tiempos con tolerancias 10⁻⁸ y 10⁻¹⁰ y un paso máximo de 0,01 s. En cada variable usa una escala nominal positiva. La mayor diferencia relativa a estas escalas en los ocho escenarios por defecto fue de 0,000961 %, en el ensayo de frecuencia en bombeo. Con una caída de tensión de red del 3 %, el caso de compensación entregó 16,85 MVAr al cabo de 15 s y la tensión terminal llegó a un mínimo de 0,9809 pu. La comparación de tiempos de acomodación y contra curvas publicadas sigue pendiente.

El equivalente mantiene la altura y los rendimientos fijos. Están pendientes la característica de la bomba de velocidad fija, el regulador de velocidad y el distribuidor en generación, un modelo más completo de excitación, las transiciones entre modos, la curva de capacidad reactiva y la evaluación en una red multibarra. Los escalones de caudal en bombeo son ensayos de sensibilidad de la ecuación hidráulica. Los avisos de potencia aparente y corriente identifican resultados fuera de nominal, sin representar la acción de protecciones.

## Lectura del punto de operación

Las tres vistas usan el mismo índice de la serie temporal. Los marcadores naranja representan el estado calculado. El selector permite recorrer los puntos previos y posteriores a la perturbación.

- **Capabilidad P–Q.** El círculo representa la corriente nominal de armadura a la tensión terminal de la muestra. Su radio en MVA es la base de 125 MVA multiplicada por la tensión terminal en pu. El caso publicado de 103 MVA de SynGenLib da ±44,90 MVAr a 92,70 MW, consistente con el círculo a 1 pu. A 69,53 MW, el círculo da ±75,99 MVAr frente al intervalo de SynGenLib de −63,73 a +57,56 MVAr. La diferencia indica la necesidad de datos de excitación y subexcitación para construir una envolvente completa. Se conserva el convenio de potencia activa negativa en bombeo.
- **Curva colina.** La referencia es el rodete reversible RPT de Iliev, Trivedi, Agnalt y Dahlhaug (2019), tabla 1 y figura 7b. Se digitalizaron aproximadamente cinco contornos sin etiquetas de eficiencia. El punto de máxima eficiencia se toma de la tabla, con n_ED = 0,221, Q_ED = 0,138 y 89,6 %. El rectángulo representa rangos marginales informados, sin garantizar que todas sus combinaciones se hayan ensayado. Para comparar, se calcula n_ED = nD/√(gH) con n en rev/s y Q_ED = Q/(D²√(gH)). El rodete del simulador de 2,32 m y la velocidad síncrona de 300 rpm son hipótesis de escala. Sin ajuste hidráulico del fabricante, la coincidencia de coordenadas no certifica la eficiencia ni la región segura. El mapa cubre turbinado. La Fig. 8 de Liu et al. incluye cortes de bombeo de otra máquina y se conserva como caso independiente.
- **Operación H–Q.** En el caso base, el producto H|Q| fija la potencia del eje con el rendimiento constante de ese modo. La vista traza esta isopotencia y la horizontal del salto prescrito. Su cruce coincide con la muestra. El ensayo opcional de bombeo muestra la intersección del corte a 13° y una conducción hipotética. En compensación síncrona se muestra caudal cero.

La Fig. 7b es de Iliev et al. (2019), *Variable-speed operation and pressure pulsations in a Francis turbine and a pump-turbine*, CC BY 3.0. [Artículo](https://doi.org/10.1088/1755-1315/240/7/072034) · [Bombeo de referencia](https://doi.org/10.1088/1755-1315/163/1/012013) · [Caso de SynGenLib](https://github.com/USN-SysOpt/syngenlib/tree/e19de798dbb533ccf96eae2a938b9f4252ad2a73/examples/worked_examples/103_MVA_worked_example)

### Cortes de bombeo del rodete B

En bombeo se muestran por separado los puntos leídos manualmente de la Fig. 8 de D. M. Liu, Z. Y. Zhao y Z. W. Guan (2018), *Numerical simulation and experimental research the characteristic at rated guide vane opening on pump-turbine*. Se seleccionó la serie negra del rodete B. La figura original se publicó bajo CC BY 3.0. La presión corresponde al corte de 13° y la eficiencia relativa al de 16°. Los valores digitalizados son aproximados. Su redondeo se expresa en 0,001 para el coeficiente de caudal, 0,01 para el de presión y 0,1 puntos porcentuales para la eficiencia relativa. [Artículo y figura 8](https://doi.org/10.1088/1755-1315/163/1/012013)

Para cada muestra del simulador se calcula la velocidad periférica u = πDn con n en rev/s. El caudal en magnitud se convierte a φ = |Q|/[(πD²/4)u] y el salto a ψ = 2gH/u², con el diámetro y la velocidad síncrona ilustrativos declarados arriba. Se interpola linealmente dentro del rango de cada corte. La lectura a 16° es un índice relativo del rodete B. El cálculo dinámico y el despacho conservan el rendimiento absoluto y la parametrización de la unidad simulada. El rodete B y el RPT de Iliev corresponden a máquinas distintas.

## Fuentes

- Jimenez-Aparicio et al. (2022). *Simulink Modeling and Dynamic Study of Fixed-Speed, Variable-Speed, and Ternary Pumped Storage Hydropower*, SAND2022-12375. La sección 2 documenta una máquina d–q, excitación IEEE AC1A, regulación del distribuidor solo en generación y ensayos sobre el sistema de 39 barras. Sirve de referencia para parametrizar y diseñar un caso de validación del modelo reducido. [Informe](https://doi.org/10.2172/1887487)
- Moon (2023). *Pumped Hydro Energy Storage: Renewable Energy Zone and Network Benefits Assessment Report*. Se consultaron el consumo aproximado en compensación síncrona y la inercia por unidad. [Informe](https://arena.gov.au/assets/2023/03/pumped-hydro-energy-storage-renewable-energy-zone-network-benefits-assessment.pdf)
- Koritarov, Kwon, Ploussard y Balducci (2022). *A Review of Technology Innovations for Pumped Storage Hydropower*, ANL-22/08. La sección 2.3.3 documenta los límites de representación en herramientas de simulación, especialmente al trasladar modelos de operación horaria a estudios de otros servicios de red. Orienta la selección del nivel de detalle del modelo. [Informe](https://doi.org/10.2172/1867238)
- Kong, Skjelbred y Abgottspon (2019). *Short-term hydro scheduling of a variable speed pumped storage hydropower plant considering head loss in a shared penstock*. Las secciones 2 a 4 permiten comparar cómo se incorpora el salto neto y la pérdida de carga al programar el bombeo. La planta del estudio tiene velocidad variable y algunos datos modificados. El despacho usa la relación entre la pérdida cuadrática de salto y la disipación cúbica de potencia. [Artículo](https://doi.org/10.1088/1755-1315/240/8/082002)

## Programa diario de operación

La evaluación usa 96 intervalos de 15 minutos y un programa prescrito de bombeo, generación o parada. El horizonte y la resolución siguen la referencia de Cao, Hu y Cai (2023), con un modelo hidráulico ilustrativo distinto de su estudio. [Artículo, secciones 2 y 5.1](https://doi.org/10.3389/fenrg.2023.1326068)

El sistema cerrado conserva el volumen total de los dos embalses. Se supone capacidad de 800 000 m³ en cada uno y áreas constantes de 200 000 y 300 000 m². El salto del formulario corresponde a los volúmenes iniciales. Después aumenta con el volumen superior y disminuye con el del inferior. Por defecto se desprecia la pérdida de carga y se usa el salto medio durante el movimiento de agua. La potencia de eje usa los rendimientos de la interfaz, con la pérdida mecánica del modelo durante el tiempo en servicio.

El caudal por modo es la aproximación de caudal fijo que entrega la potencia de referencia en el salto inicial. El programa calcula cuánto tiempo puede mantenerse ese caudal antes de llenar o vaciar un embalse. Tras ese límite, se supone que la unidad se detiene durante el resto del intervalo. La potencia y el caudal reportados son promedios de los 15 minutos. Esta evaluación sirve para comprobar balances. El perfil de rampas admite puntos de generación. Los tiempos de maniobra, los precios y el volumen de cierre objetivo quedan fuera del despacho.

El campo opcional `pump_system` de `/api/dispatch` admite `{"length_m":7500,"diameter_m":3,"darcy":0.02}`. Activa el [cálculo por intersección](ecuaciones.md#intersección-de-bomba-y-conducción) y excluye prescribir el caudal de bombeo. El CSV distingue salto estático medio, pérdida y salto en servicio. En `/api/dispatch/simulate` se usa el mismo programa dentro de `schedule` y se puede añadir `second` junto a `interval` para inspeccionar el punto instantáneo.

Al añadir `"generation_losses": true` dentro de `pump_system`, la unidad descuenta la pérdida al generar. Para las rampas se integra la disipación cúbica hasta el instante de parada. El CSV registra la resistencia de generación en s²/m^5 y la energía de fricción en MWh hidráulicos. Se conserva la media por volumen para el salto del punto equivalente. El apartado de [ecuaciones](ecuaciones.md#pérdidas-al-generar-con-la-misma-conducción) detalla el cálculo y el contraste con los ensayos de Zhou et al. (2022).

Para un intervalo con tiempo en servicio, el botón **Simular intervalo en las curvas** lleva su modo, caudal en servicio y salto medio a un ensayo local de caída de tensión del 3 %. La simulación calcula el equilibrio eléctrico para la potencia de eje de ese punto. La potencia del programa es la potencia en servicio multiplicada por la fracción activa del intervalo. El ensayo informa un punto representativo a salto fijo y no modela el arranque, la parada o una trayectoria completa dentro de los 15 minutos. La misma simulación alimenta los gráficos temporales, las vistas P–Q, colina y H–Q, y el diagrama. El mapa de referencia continúa cubriendo solo turbinado.

## Tiempo de acomodación

Cada señal se compara con un equilibrio posterior resuelto con las ecuaciones del transitorio, la tensión de red tras el escalón y la nueva velocidad síncrona. El equilibrio se acepta si el residuo es pequeño y el ángulo queda entre −90° y +90°. La banda es el mayor valor entre el 2 % del cambio de equilibrio y un piso de resolución de 0,125 MW para P, 0,125 MVAr para Q, 0,00001 pu para velocidad y 0,0001 pu para tensión. Estos pisos son criterios de reporte del simulador. Se registra la primera muestra entre el último cruce hacia fuera de la banda y el final, con al menos 1 s observado en banda. Un horizonte insuficiente se muestra como «No observado». La integración detenida por pérdida de sincronismo queda sin métrica.

El comparador aplica el mismo escalón de tensión o frecuencia a los tres modos, incluidos los parámetros de equipo y el horizonte ingresados. La referencia es el equilibrio de este modelo. Los casos de velocidad fija de Sandia sirven de contraste cualitativo porque usan un escalón de carga sobre una red de 39 barras y un regulador de velocidad en generación. Los tiempos de este comparador corresponden a una perturbación impuesta en un equivalente de Thévenin. [Sandia, secciones 2.1 a 2.3](https://doi.org/10.2172/1887487)

### Envolvente publicada de 103 MVA

El panel de referencia muestra datos derivados de SynGenLib en generación a 11 kV, equivalentes a 1 pu. Se usaron la configuración del ejemplo de 103 MVA y el cálculo `BranchCalculationModel` sin transformador de `worked_example_103_mva.py`, con el modelo de saturación no lineal especificado allí. Las potencias de entrada recorren de 0 a 103 MW y se evaluaron en `GeneratorOperatingPoint(P, 0, 11)` en la revisión e19de79. El gráfico interpola linealmente los valores calculados entre muestras y muestra por separado armadura, excitación máxima y estabilidad en subexcitación. La curva de estabilidad representa el modelo de la referencia. Los valores de salida se almacenan en el JSON, sin incorporar SynGenLib al entorno del simulador. [Ejemplo y configuración](https://github.com/USN-SysOpt/syngenlib/tree/e19de798dbb533ccf96eae2a938b9f4252ad2a73/examples/worked_examples/103_MVA_worked_example) · [Artículo](https://doi.org/10.1016/j.softx.2026.102645)

En el punto P = 69,525 MW se reproduce el intervalo publicado de −63,7263 a +57,5561 MVAr. La armadura por sí sola daría ±75,9952 MVAr. Este ejemplo evalúa el rotor y la estabilidad con los parámetros de su generador. El diagrama alternativo del repositorio usa un transformador con X = 0,129 pu. La unidad simulada de 125 MVA conserva el límite provisional a su tensión instantánea y requiere parámetros propios para determinar los límites adicionales.
