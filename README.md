# Ecosistema de microservicios: autenticación y catálogo

Implementación de laboratorio para la Semana 14: dos servicios Django independientes, cada uno con su propia base PostgreSQL, autenticación JWT, llamadas HTTP trazables, Docker Compose y despliegue en Kubernetes.

> Los valores de `.env.example` y `k8s/secret.yaml.template` son exclusivamente para desarrollo. Sustitúyelos antes de exponer el sistema; no reutilices secretos de laboratorio en producción.

## Arquitectura

```mermaid
flowchart LR
    client["Cliente externo"]

    subgraph auth_domain["Autenticación"]
        auth["Auth Service<br/>Django · :8000"]
        auth_db[("PostgreSQL Auth<br/>authdb")]
        auth -->|"usuarios / credenciales"| auth_db
    end

    subgraph catalog_domain["Catálogo"]
        catalog["Catalog Service<br/>Django · :8000"]
        catalog_db[("PostgreSQL Catálogo<br/>catalogdb")]
        catalog -->|"productos"| catalog_db
    end

    client -->|"POST /api/token/<br/>credenciales"| auth
    auth -->|"JWT firmado · HS256"| client
    client -->|"GET /api/products/<br/>Authorization: Bearer JWT"| catalog
    catalog -->|"GET /api/verify/<br/>Bearer JWT · X-Request-ID<br/>(GET /api/session/)"| auth
    auth -->|"token válido / inválido"| catalog

    probes["Health checks<br/>/health/ · /health/live/"]
    probes -.-> auth
    probes -.-> catalog
```

Los servicios no comparten esquema ni credenciales de base de datos. El JWT firmado por Auth lleva `sub`, `iss`, `iat`, `exp` y `jti`; Catálogo comprueba firma, emisor y expiración antes de aceptar cualquier ruta `/api/`. `/health/` comprueba dependencias y `/health/live/` solo informa si el proceso está vivo.

## Estructura

```text
auth-service/       Emisión/verificación de JWT, usuarios y health checks
catalog-service/    API de productos, middleware JWT y cliente inter-servicio
k8s/                ConfigMap, Secret de ejemplo, StatefulSets, Deployments,
                    Services, probes, Ingress, Jobs de inicialización y NetworkPolicies
scripts/            Cliente de integración ejecutable
docker-compose.yml  Dos servicios y dos PostgreSQL aislados
```

## Requisitos

- Docker Desktop con Docker Compose v2.
- Para Kubernetes: Minikube o k3s con soporte de PVC e Ingress NGINX.
- Python 3.11+ únicamente para ejecutar `scripts/demo_client.py` localmente.

## Ejecución con Docker Compose

En PowerShell, desde la raíz del proyecto:

```powershell
Copy-Item .env.example .env
```

Para un entorno local desechable se puede usar el `.env` de ejemplo. En un entorno compartido, configura valores propios, en especial `DJANGO_SECRET_KEY`, `JWT_SECRET` (mínimo 32 caracteres), las dos contraseñas de base de datos y la contraseña de demostración (mínimo 12 caracteres). Arranca y espera a que los cuatro contenedores estén saludables:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f auth-service catalog-service
```

Las migraciones se ejecutan al iniciar cada contenedor. Auth crea el usuario inicial una sola vez; si ya existe, no modifica su contraseña. Para cambiar usuarios, utiliza `docker compose exec auth-service python manage.py createsuperuser`.

Ejecuta el flujo de login, catálogo, validación inter-servicio y rechazo sin token:

```powershell
python -m pip install requests
$env:AUTH_URL = "http://localhost:18000"
$env:CATALOG_URL = "http://localhost:18001"
$env:DEMO_USERNAME = "demo"
$env:DEMO_PASSWORD = "change-me-local-only"
python scripts/demo_client.py
```

El cliente lee `DEMO_USERNAME`, `DEMO_PASSWORD`, `AUTH_URL` y `CATALOG_URL` del entorno; no carga `.env` por sí mismo. Los puertos de host predeterminados son 18000/18001; si están ocupados, cambia `AUTH_PORT` y `CATALOG_PORT` en `.env` y pasa esos mismos puertos al cliente. Para comprobar disponibilidad manualmente:

```powershell
Invoke-RestMethod http://localhost:18000/health/
Invoke-RestMethod http://localhost:18001/health/
```

Limpieza de los contenedores y redes, conservando las bases de datos:

```powershell
docker compose down
```

Para borrar también los datos persistidos del laboratorio:

```powershell
docker compose down -v
```

## Despliegue en Minikube o k3s

El contexto Kubernetes debe estar activo y contar con un StorageClass por defecto. En Minikube, habilita Ingress y compila/carga las imágenes locales:

```powershell
minikube addons enable ingress
docker compose build
minikube image load microservices-auth:local
minikube image load microservices-catalog:local
kubectl apply -f k8s/namespace.yaml
```

Prepara secretos individuales (no guardes el resultado real en el repositorio). Genera cadenas aleatorias, de al menos 32 caracteres para JWT, en tu equipo:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Copia `k8s/secret.yaml.template` a `k8s/secret.yaml` y reemplaza todos los `REPLACE_...`. Usa la misma cadena larga de JWT en ambos servicios, un secreto Django distinto y dos contraseñas PostgreSQL seguras. Las dos URLs de base de datos deben incluir la contraseña de su propia base. El `.gitignore` excluye `k8s/secret.yaml`.

Despliega primero la configuración y las bases, y espera a que estén listas:

```powershell
kubectl apply -f k8s/secret.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/auth-db.yaml
kubectl apply -f k8s/catalog-db.yaml
kubectl -n microservices rollout status statefulset/auth-db --timeout=180s
kubectl -n microservices rollout status statefulset/catalog-db --timeout=180s
```

Inicializa cada esquema una sola vez con Jobs (evita que varias réplicas compitan por ejecutar migraciones al arrancar):

```powershell
kubectl apply -f k8s/init-jobs.yaml
kubectl -n microservices wait --for=condition=complete job/auth-init --timeout=180s
kubectl -n microservices wait --for=condition=complete job/catalog-init --timeout=180s
```

Despliega las aplicaciones, políticas de red e Ingress:

```powershell
kubectl apply -f k8s/auth-service.yaml
kubectl apply -f k8s/catalog-service.yaml
kubectl apply -f k8s/networkpolicy.yaml
kubectl apply -f k8s/ingress.yaml
kubectl -n microservices rollout status deployment/auth-service --timeout=180s
kubectl -n microservices rollout status deployment/catalog-service --timeout=180s
kubectl -n microservices get pods,svc,ingress
```

Para Minikube, crea entradas en el archivo `hosts` de Windows con la IP de `minikube ip`:

```text
<MINIKUBE_IP> auth.microservices.local catalog.microservices.local
```

En k3s, apunta ambos nombres a la IP del Ingress configurado. El Ingress necesita el controlador NGINX y las políticas de red necesitan un plugin CNI que implemente NetworkPolicy. Si el CNI no las aplica, los servicios seguirán aislados por sus Service/credenciales, pero las reglas de red no se harán cumplir.

Comprueba el escalado y el rollout sin interrupción:

```powershell
kubectl -n microservices scale deployment/catalog-service --replicas=3
kubectl -n microservices rollout status deployment/catalog-service
kubectl -n microservices get pods -l app=catalog-service
kubectl -n microservices scale deployment/catalog-service --replicas=2
```

Al terminar:

```powershell
kubectl delete namespace microservices
```

Eliminar el namespace borra también los PVC del laboratorio en configuraciones habituales; respalda cualquier dato que quieras conservar.

## API y contrato de comunicación

| Emisor → receptor | Método y endpoint | Headers | Timeout / reintentos | Respuesta esperada |
|---|---|---|---|---|
| Cliente → Auth | `POST /api/token/` | `Content-Type: application/json`, `X-Request-ID` | cliente: 2 s conexión / 5 s lectura; sin retry de credenciales | `200` con `access_token`; `400` entrada incompleta; `401` credenciales inválidas |
| Cliente → Catálogo | `GET /api/products/` | `Authorization: Bearer <JWT>`, `X-Request-ID` | 2 s conexión / 5 s lectura; sin retry automático | `200` productos; `401` JWT ausente/inválido/expirado; `429` límite excedido |
| Catálogo → Auth | `GET /api/verify/` | `Authorization: Bearer <JWT>`, `X-Request-ID` | 3 intentos; backoff exponencial desde 0.25 s; retry en `429`, `500`, `502`, `503`, `504`; timeout 2 s / 3 s | `200` token válido; Catálogo propaga `401`/`429` y traduce caída del upstream a `503` |
| Monitor → servicio | `GET /health/` | ninguno | probes con timeout de 2 s | comprueba DB; Catálogo comprueba también Auth |
| Monitor → servicio | `GET /health/live/` | ninguno | probe de vida, sin dependencia externa | `200` si el proceso responde |

`X-Request-ID` aceptado (1–128 caracteres ASCII alfanuméricos, punto, guion o guion bajo) se propaga entre servicios y vuelve en la respuesta. Si falta o no es válido, se genera un UUID. El límite de `120/minute` de DRF da respuestas `429`; el almacenamiento en memoria del throttle es por proceso, no distribuido entre réplicas.

Los endpoints para el cliente local son `http://localhost:18000` (Auth) y `http://localhost:18001` (Catálogo). Con Kubernetes se usan `auth.microservices.local` y `catalog.microservices.local`.

## Observabilidad, evidencias y validación de la rúbrica

- Health, readiness y liveness: endpoints independientes y probes en ambos Deployments; readiness incluye dependencias, liveness no reinicia un servicio solo porque otra dependencia esté temporalmente caída.
- Escalado: Catálogo tiene 2 réplicas iniciales y recursos declarados; el procedimiento anterior escala a 3 y valida rollout/pods.
- Logs: Django/Gunicorn escribe a stdout/stderr para `docker compose logs` y `kubectl logs`; cada respuesta devuelve `X-Request-ID`.
- Métricas: `GET /metrics` expone métricas Django/Prometheus en cada servicio; los Services Kubernetes tienen anotaciones de scrape. La NetworkPolicy permite scrape desde el namespace `monitoring`; ajusta el selector si Prometheus corre en otro namespace y limita el endpoint en despliegues no aislados.
- Bases: dos PostgreSQL y volúmenes separados en Compose; dos StatefulSets y PVC independientes en Kubernetes.
- Seguridad: imágenes multi-stage, usuario no root, filesystem de solo lectura y capacidades descartadas en apps; Secrets y NetworkPolicies incluidos. En producción, usa gestor de secretos externo, TLS en Ingress, rotación de claves y NetworkPolicies con CNI compatible.

Capturas que deben anexarse al entregable de laboratorio después de ejecutar en tu máquina:

1. `docker compose ps` con ambos servicios y ambas bases saludables.
2. Salida de `python scripts/demo_client.py` con token válido, catálogo y el `401` sin token.
3. `kubectl -n microservices get pods,svc,ingress` con los pods listos.
4. `kubectl -n microservices get hpa` (solo si se configura HPA adicional) o `kubectl ... get pods -l app=catalog-service` mostrando 3 réplicas tras el escalado.
5. Logs de ambos servicios mostrando un mismo `X-Request-ID` durante `/api/session/`.

No se incluyen capturas simuladas: deben corresponder al despliegue real ejecutado y a los comandos anteriores.

## Reflexión técnica

**¿Cuándo conviene un monolito frente a microservicios?** Un monolito modular suele ser mejor con un dominio pequeño, un equipo reducido o cambios que siempre se liberan juntos: disminuye latencia, configuración y carga operativa. Microservicios tienen sentido cuando dominios y equipos necesitan despliegue, escalado o disponibilidad independientes y existe capacidad para operar observabilidad, redes, secretos y consistencia distribuida.

**¿Qué falla primero si se omite readiness?** Un pod puede recibir tráfico antes de completar migraciones, conectar su DB o estar listo para servir. El balanceador seguiría enviándole peticiones, causando fallos intermitentes aunque el proceso esté vivo. Liveness no reemplaza readiness: solo detecta si reiniciar el proceso puede recuperarlo.

**¿Cómo escalar sin downtime?** Ejecutar varias réplicas detrás de Service/Ingress, definir readiness y recursos, mantener `maxUnavailable: 0` (con al menos dos réplicas) y `maxSurge: 1`, usar terminación gradual y `maxUnavailable` coherente con la capacidad; revisar compatibilidad de esquema y aplicar migraciones expand/contract antes de retirar columnas. Las réplicas de aplicación son stateless. La disponibilidad de PostgreSQL requiere una estrategia aparte (operador/servicio gestionado, backups y recuperación); un StatefulSet único de laboratorio no es alta disponibilidad.

## Pruebas

Con el stack iniciado:

```powershell
docker compose exec auth-service python manage.py test
docker compose exec catalog-service python manage.py test
```
