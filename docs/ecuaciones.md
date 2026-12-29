# Ecuaciones ejecutadas por el simulador

## Bases, magnitudes y signos

La base trifásica es Sᵦ = 125 MVA, Vᵦ = 18 kV línea a línea y fᵦ = 60 Hz. Iᵦ = Sᵦ/(√3 Vᵦ), Zᵦ = Vᵦ²/Sᵦ y los valores por unidad son V/Vᵦ, I/Iᵦ, Z/Zᵦ, P/Sᵦ y Q/Sᵦ. Las salidas eléctricas tienen P en MW y Q en MVAr. El caudal q en m³/s es positivo hacia el embalse inferior. La potencia eléctrica positiva sale hacia la red. δ se mide en radianes eléctricos relativos a la red y se entrega en grados con δ·180/π. w es la velocidad mecánica en pu y Ω = Ωᵦw en rad/s. El modelo usa 300 rpm nominales y 24 polos como referencia ilustrativa, con Ωᵦ = 2π·300/60.

## Potencia hidráulica y condiciones de modo

Pₕ = ρgHq·ηₜ/10⁶ MW en generación y Pₕ = ρgHq/(ηᵦ·10⁶) MW en bombeo. H es salto efectivo en m, ρ = 1000 kg/m³, g = 9,80665 m/s², y ηₜ y ηᵦ son los rendimientos indicados, por defecto 0,90 y 0,88. En compensación síncrona q = 0 y Pₕ = 0. Para el equilibrio de referencia, el caudal resuelve Pₕ = P₀ + Pₗ con P₀ = 100 MW, −120 MW o −Pₗ según el modo y con Pₗ = 1 MW. Si un intervalo prescribe q, el equilibrio usa P₀ = Pₕ(q,H) − Pₗ. Afuera del programa diario, el salto es constante durante el ensayo. La vista H–Q dibuja H(q′) = H₀|q₀|/|q′| para el mismo valor de |Pₕ| y el mismo rendimiento. El punto se cruza con el salto prescrito H₀. La vista no usa una característica calibrada de máquina y conducción.

## Eje, energía e inercias

El eje se considera rígido. Para cada parte rotatoria, Jᵢ = mᵢkᵢ² con masa m en kg, radio de giro k en m y momento polar J en kg·m². En modo físico, J = Jrotor + Jrodete, energía cinética a velocidad nominal W = JΩᵦ²/2 e inercia Hᵢₙ = W/(10⁶Sᵦ) en s. Las masas y radios son ilustrativos: rotor 280 000 kg y 1,62 m, rodete 125 000 kg y 1,10 m. El modo equivalente utiliza Hᵢₙ configurado y reporta J = 2Hᵢₙ·10⁶Sᵦ/Ωᵦ². En ambos casos Hᵢₙ se restringe a [1,12] s. La interacción electromagnética está en el par del generador y el ángulo relativo. El modelo no tiene un término independiente de inercia electromagnética ni estados de torsión del eje.

Tₕ = 10⁶Pₕ/Ω y Tₑ = 10⁶P/Ω en N·m. En base de par Tᵦ = 10⁶Sᵦ/Ωᵦ, el balance es 2Hᵢₙ·dw/dt = (Pₕ/Sᵦ)/w − Re(S)/w − Pₗ/Sᵦ − D(w−wɡ), con D = 10 pu y wɡ = fɡ/fᵦ. La dinámica angular es dδ/dt = 2πfᵦ(w−wɡ). El término D representa amortiguamiento y Pₗ/Sᵦ un par de pérdida constante en pu en la dinámica.

## Generador, red, excitación e inicialización

La f.e.m. interna es E·exp(jδ). Con la red de Thévenin Vɡ real, I = [E·exp(jδ)−Vɡ]/[j(Xₘ+Xɡ)], Vₜ = Vɡ+jXɡI, S = Vₜ·conj(I), P = Sᵦ·Re(S) y Q = Sᵦ·Im(S). Xₘ y Xɡ son reactancias pu del generador y la red, por defecto 0,35 y 0,20. No hay resistencia en este equivalente. El regulador calcula Ec = clip[E₀ + Kₐ(1−|Vₜ|), 0,50, 1,80] y dE/dt = (Ec−E)/Tₐ. Los valores por defecto son Kₐ = 15 y Tₐ = 0,30 s. El estado inicial usa Vɡ = 1, w = 1. Se resuelve P = P₀ y |Vₜ| = 1 para δ y E₀. El residuo debe ser menor o igual a 10⁻⁹, con |δ| < π/2 y E inicial dentro de los límites de excitación.

## Cronograma e integración por segmentos

En t = tₖ se reemplaza solo el desvío de cada entrada programada. A partir de los desvíos persistentes a y b en % y c en Hz, Vɡ = 1+a/100, q = q₀(1+b/100) y fɡ = fᵦ+c. El evento se aplica al inicio de su segmento. δ, w y E se copian desde el extremo izquierdo, mientras I, Vₜ, P y Q se vuelven a evaluar con las nuevas entradas. Antes del primer evento se conserva el equilibrio. Cada avance calcula tfin = tactual+N y reintegra desde cero para mantener reproducibilidad aun al editar eventos previos. Se usan hasta 32 cambios y 120 s en la línea de tiempo. El intervalo clásico admite un evento y 4–60 s. El solver RK45 usa paso máximo 0,05 s, tolerancia relativa 10⁻⁶ y absoluta 10⁻⁸, y genera unas 25 muestras por segundo. Se detiene al llegar a |δ| = π.

Para cada evento se resuelven dw/dt = 0 y dE/dt = 0 con w = wɡ. El equilibrio se acepta con |δ| < π/2 y residuo máximo < 10⁻⁸. Para cada salida y, la banda es max(bmín, 0,02|yref−yizq|). Los pisos para P, Q, w, |Vₜ|, q y E son 0,125 MW, 0,125 MVAr, 0,00001 pu, 0,0001 pu, 0,001 m³/s y 0,0001 pu. El tiempo de acomodación es el de la primera muestra posterior a la última salida de banda, menos tₖ, si el resto del segmento permanece al menos 1 s en banda. El régimen observado es la última muestra del segmento si todas las señales cumplen; en otro caso se informa «no observado».

## Capabilidad, colina y referencias de bombeo

El límite provisional de estator de la unidad simulada satisface √(P²+Q²) ≤ Sᵦ|Vₜ| para I nominal = 1 pu. El caso independiente SynGenLib usa 103 MVA y 11 kV. La envolvente deriva de las intersecciones de límites de la referencia. Entre los puntos guardados se usa y(x) = y₁+(y₂−y₁)(x−x₁)/(x₂−x₁) dentro del intervalo tabulado. A P = 69,525 MW se obtiene Q de −63,7263 a +57,5561 MVAr. El límite por excitación máxima y el de estabilidad de ese generador se muestran por separado.

La colina de Iliev usa n_ED = nD/√(gH) y Q_ED = q/(D²√(gH)), con n = 300w/60 en rev/s y D = 2,32 m como hipótesis de similitud. Los avisos prueban 0,17 ≤ n_ED ≤ 0,27 y 0,06 ≤ Q_ED ≤ 0,17. El mejor punto informado es (0,221; 0,138), con 89,6 %. Los contornos digitalizados carecen de nivel publicado. En bombeo se emplean los cortes de Liu con u = πDn, φ = |q|/[(πD²/4)u] y ψ = 2gH/u². La presión corresponde al corte de 13° y la eficiencia relativa al de 16°. Se interpola únicamente dentro de cada corte. El dominio rectangular de la colina es un resumen marginal de los ensayos, no una región operativa certificada.

## Programa diario y restricciones

El programa tiene 96 intervalos de Δt = 900 s. Cada cambio fija el modo y la magnitud prescrita hasta el siguiente. La parada usa qsol = 0. Las consignas positivas ingresadas se firman según el modo. Sin consigna se usa el caudal de referencia compatible con P₀ a salto inicial. Con consigna explícita se aplica |q| ≤ (Sᵦ ± Pₗ)/|Pₕ(±1,Hmáx)|, sumando Pₗ en generación y restándolo en bombeo. Hmáx es el mayor salto entre el inicio y el fin provisional. Este techo es de potencia activa y no garantiza toda la envolvente eléctrica. Los caudales en bombeo prescritos se tratan como hipótesis mientras falten las características propias de la bomba y la conducción.

El volumen total Vtotal = Vsup + Vinf se conserva. El volumen superior admisible va de max(0,Vtotal−C) a min(C,Vtotal), con C = 800 000 m³ por embalse. Vsup,sig = clip(Vsup−qΔt,Vsup,mín,Vsup,máx), Vinf = Vtotal−Vsup. El caudal medio efectivo es (Vsup−Vsup,sig)/Δt. La fracción en servicio es min[1, |Vsup−Vsup,sig|/(|q|Δt)], y vale cero cuando q = 0. El salto H(V) = Hinicial+(Vsup−Vsup,0)(1/Asup+1/Ainf), con áreas ilustrativas 200 000 y 300 000 m². Se usa Hmedia evaluado en el volumen medio del intervalo. La potencia media es la fracción en servicio multiplicada por [Pₕ(q,Hmedia)−Pₗ]. Las energías suman los MW medios positivos o el valor absoluto de los negativos por 0,25 h. La vista dinámica de un intervalo usa q en servicio y Hmedia. El balance usa el caudal medio efectivo.

## Representación del equipo y trazabilidad

El corte 3D y el diagrama son esquemas de la unidad. La escena usa rotaciones de cámara sobre los ejes vertical y lateral, proyección ortográfica a escala de pantalla y orden por profundidad media de las caras. Los embalses, la válvula, la conducción y el distribuidor se rotulan en el diagrama. En esta versión, la válvula y el distribuidor no tienen una dinámica separada. El ensayo en tiempo no acopla la evolución del volumen dentro de la escala de segundos. El programa diario no optimiza precios ni impone un volumen final objetivo.

Implementación: [dinámica, fasores e inicialización](../model.py), [masas e inercia](../inertia.py), [acomodación](../settling.py), [despacho](../dispatch.py), [curva colina y capabilidad](../operation.py), [cortes de bombeo](../pump_reference.py), [datos P–Q](../web/reference-pq-103.json) y [vista 3D](../web/unit.js).

Fuentes: [Sandia SAND2022-12375](https://doi.org/10.2172/1887487), [Iliev et al., Fig. 7b y tabla 1](https://doi.org/10.1088/1755-1315/240/7/072034), [Liu et al., Fig. 8](https://doi.org/10.1088/1755-1315/163/1/012013), [SynGenLib](https://doi.org/10.1016/j.softx.2026.102645) y [Cao et al., intervalos diarios](https://doi.org/10.3389/fenrg.2023.1326068).

El botón de pausa cancela el avance pendiente en el navegador y conserva el último reloj confirmado. Reiniciar vuelve a t = 0 para el siguiente ensayo. La ejecución completa se recomputa a partir del estado inicial y los eventos. Así se conserva el estado previo aunque el servidor no mantenga una sesión.
