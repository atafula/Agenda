# Agenda

> Tu calendario personal en el móvil. Sin cuentas, sin rastreos, sin complicaciones.

## Características

- **Agenda del día**: tus eventos con horas a la izquierda, la hora actual y los huecos libres
- **Semana / semana**: rejilla horaria (Semana en el móvil, semana completa en pantallas anchas); toca un hueco para crear un evento
- **Mes**: puntos de color por día y la lista del día elegido
- **Eventos**: todo el día o con hora, ubicación, notas y repetición (cada día, semana, mes o año)
- **Calendarios**: Trabajo, Personal, Salud, Estudio y Festivos de España; ocúltalos, renómbralos o cambia su color
- **Búsqueda** que ignora tildes y mayúsculas
- **Modo oscuro**: automático o elegido en Ajustes
- **Copia de seguridad**: copia tus datos en JSON e impórtalos en otro dispositivo
- **Gestos**: desliza a los lados para cambiar de día, semana o mes

Los datos se guardan en tu navegador (localStorage). Haz una copia de vez en cuando desde **Ajustes → Tus datos**.

## Instalación en el móvil

### iPhone (iOS)
1. Abre la app en **Safari**
2. Pulsa el botón compartir ↑
3. **Añadir a pantalla de inicio**

### Android
1. Abre la app en **Chrome**
2. Tres puntos ⋮ → **Añadir a pantalla de inicio**

## Publicar en GitHub Pages

**Settings → Pages → Branch: main → / (root) → Save**. En unos minutos estará en `https://TU-USUARIO.github.io/agenda/`.



## Cuentas con Firebase (opcional)

La app funciona sin cuenta (datos en el navegador). Para iniciar sesión y sincronizar entre dispositivos:

1. En [console.firebase.google.com](https://console.firebase.google.com) crea un proyecto y añade una **app web**.
2. **Authentication → Sign-in method**: activa *Google* y *Correo/contraseña*. En *Settings → Authorized domains* añade `atafula.github.io`.
3. **Firestore Database**: créala y pon estas reglas:

```
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    match /users/{uid}/{document=**} {
      allow read, write: if request.auth != null && request.auth.uid == uid;
    }
  }
}
```

4. Copia la configuración de la app web en `firebase-config.js` (hay un ejemplo comentado) y haz commit.
