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

## Fuentes

- Jimenez-Aparicio et al. (2022). *Simulink Modeling and Dynamic Study of Fixed-Speed, Variable-Speed, and Ternary Pumped Storage Hydropower*, SAND2022-12375. La sección 2 documenta una máquina d–q, excitación IEEE AC1A, regulación del distribuidor solo en generación y ensayos sobre el sistema de 39 barras. Sirve de referencia para parametrizar y diseñar un caso de validación del modelo reducido. [Informe](https://doi.org/10.2172/1887487)
- Moon (2023). *Pumped Hydro Energy Storage: Renewable Energy Zone and Network Benefits Assessment Report*. Se consultaron el consumo aproximado en compensación síncrona y la inercia por unidad. [Informe](https://arena.gov.au/assets/2023/03/pumped-hydro-energy-storage-renewable-energy-zone-network-benefits-assessment.pdf)
- Koritarov, Kwon, Ploussard y Balducci (2022). *A Review of Technology Innovations for Pumped Storage Hydropower*, ANL-22/08. La sección 2.3.3 documenta los límites de representación en herramientas de simulación, especialmente al trasladar modelos de operación horaria a estudios de otros servicios de red. Orienta la selección del nivel de detalle del modelo. [Informe](https://doi.org/10.2172/1867238)
- Kong, Skjelbred y Abgottspon (2019). *Short-term hydro scheduling of a variable speed pumped storage hydropower plant considering head loss in a shared penstock*. Las secciones 2 a 4 permiten comparar cómo se incorpora el salto neto y la pérdida de carga al programar el bombeo. La planta del estudio tiene velocidad variable y algunos datos modificados. Se cita como referencia para el despacho futuro. [Artículo](https://doi.org/10.1088/1755-1315/240/8/082002)
