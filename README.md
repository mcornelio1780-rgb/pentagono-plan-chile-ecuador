# Pentágono · Plan de escalamiento Chile y Ecuador

Página estática (un solo `index.html`, sin compilación) con el plan de escalamiento, el plan de 14 días, la investigación de mercado, la regulación y pólizas y el plan de comunicaciones.

## Estructura

```
index.html                      la página completa (estilos, datos y scripts adentro)
vercel.json                     cabeceras para Vercel (no indexar en buscadores)
robots.txt                      pide a los buscadores no indexar
herramientas/buscador-contactos script de búsqueda de contactos (Python, Windows y Mac)
```

## Subir a GitHub

1. Cree un repositorio **privado** en GitHub (recomendado: la página tiene datos internos).
2. Suba el contenido de esta carpeta: en GitHub, "Add file" › "Upload files" y arrastre todo, o por terminal:

```
git init
git add .
git commit -m "Plan de escalamiento Chile y Ecuador"
git branch -M main
git remote add origin https://github.com/<usuario>/pentagono-plan-chile-ecuador.git
git push -u origin main
```

## Publicar en Vercel

1. En vercel.com: "Add New" › "Project" › importe el repositorio.
2. Framework Preset: **Other**. Build Command: vacío. Output Directory: vacío (raíz).
3. "Deploy". Cada `git push` a `main` vuelve a publicar.

## Notas

- La página no necesita servidor ni base de datos. El avance de tareas y la lista de verificación se guardan en el navegador de cada persona.
- Las fuentes tipográficas se cargan desde Google Fonts.
- Para editar contenidos, busque el texto dentro de `index.html`.
