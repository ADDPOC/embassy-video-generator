# Make it your own

You can give your copy your own name, logo and colors without changing any code. Your branding lives in one folder, `app-data/brand`, which stays on your PC and is never uploaded by git.

## 1. Make your brand file

Create the folder `app-data\brand` and put a file called `brand.json` in it:

```json
{
  "name": "Sunset",
  "name_highlight": "Studios",
  "tagline": "Videos by Sunset Studios",
  "logo": "my-logo.png",
  "about_image": "my-big-logo.png",
  "colors": {
    "accent": "#d9480f",
    "accent_light": "#ffa94d",
    "highlight": "#fcc419",
    "highlight_light": "#ffe066"
  }
}
```

| Setting | What it changes |
|---|---|
| `name` and `name_highlight` | The title. The second part is shown in your highlight color. |
| `tagline` | The small line under the title. |
| `logo` | The small picture at the top left and in the browser tab. A square works best. |
| `about_image` | The large picture on the About page. |
| `accent`, `accent_light` | Selected buttons, lines and links. |
| `highlight`, `highlight_light` | Headings and the main "Make this clip" button. |

Colors are written as `#` and six digits. Leave out anything you don't want to change, and the default is used.

## 2. Add your pictures

Put the picture files named in `brand.json` in the same `app-data\brand` folder. PNG, JPG, WebP, SVG and ICO work. Only use pictures you own or have permission to use.

## 3. Restart

Close the program's window and start it again. If the page still shows the old look, refresh it with Ctrl+F5.

## 4. Optional: your own desktop icon

1. Turn your logo into an `.ico` file with any icon converter, and save it in `app-data\brand`.
2. Right-click the desktop, choose New, then Shortcut, and pick `Start Video Generator.bat`.
3. Give the shortcut your name, then open its Properties, choose Change Icon, and pick your `.ico` file.

You can also copy `Start Video Generator.bat`, give the copy your own name, and change the `title` line inside it, which names the program's window.

## Rules when you share a rebranded copy

- **Keep the ComfyUI credit.** Leave the "Built on ComfyUI" text on the About page, and keep `CREDITS.md`, `LICENSE` and the `licenses` folder with your copy.
- **Don't use the ComfyUI name or logo as your branding.** Comfy Org's brand rules say not to put "Comfy" in your product's name, change their logo, or suggest they endorse you. Saying your project is "built on ComfyUI" is fine. See https://www.comfy.org/brand.
- **Share your code changes.** The code is under GPL version 3, so if you give someone a changed version, you must also give them its source code under the same license.
- **Pick your own name and logo.** Don't use someone else's.

This is a plain-language summary, not legal advice. Read the licenses themselves before sharing widely.
