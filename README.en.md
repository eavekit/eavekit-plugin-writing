<img src="docs/banner.svg" width="100%" alt="Writing: pause for a moment and your draft is saved">

# Writing

[简体中文](README.md) | English

[![Version](https://img.shields.io/github/v/release/eavekit/eavekit-plugin-writing?label=Version)](https://github.com/eavekit/eavekit-plugin-writing/releases/latest)
[![Tests](https://img.shields.io/github/actions/workflow/status/eavekit/eavekit-plugin-writing/check.yml?event=pull_request&label=Tests)](https://github.com/eavekit/eavekit-plugin-writing/actions/workflows/check.yml)
[![Framework](https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-writing%2Fmain%2Fpyproject.toml&search=eavekit%3E%3D%28%5B0-9.%5D%2B%29&replace=%E2%89%A5%20$1&label=Framework&color=blue)](https://github.com/eavekit/eavekit/releases)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-writing%2Fmain%2Fpyproject.toml&label=Python)](https://www.python.org/downloads/)
[![License](https://img.shields.io/github/license/eavekit/eavekit-plugin-writing?label=License)](LICENSE)

Edit your site's posts and data, with drafts saved automatically and published when you're ready.

## What it does

- Drafts are saved automatically and encrypted. Two windows editing at once don't overwrite each other. A version is kept every ten minutes, and you can restore it.
- Live preview while you edit, with a tap to switch on a phone. The preview uses your site's own formatting, which your site connects.
- See the changed lines before you publish. Only lines you changed are modified. Comments, quotation marks and order stay as they are. Publishing stops if the post was changed somewhere else.
- If new content looks like it contains a phone number or ID number, you're warned before publishing and decide whether to go on.
- Posts can be hidden or scheduled.
- Supports special types of pages, such as project introductions, which you can create, turn off and give extra fields. Your site defines the types.
- Edit pages such as “About” and “Changelog”, and links, projects, awards and milestones.
- Everything you can edit is in one “Site data” list, with common items first and rare ones collapsed, and can be searched by name and content.
- A project's introduction, buttons, Q&A and text are edited in one place and published together.
- Edit small pieces such as notices and sponsor information: add, delete, sort and replace images, and draw small icons pixel by pixel. Your site defines what can be edited.
- Lists images with their size and where they're used. Click to go there. Images that aren't used can be deleted, and replacing one keeps its URL.
- New images are compressed first, and the place they were taken is removed. Posts with a password are searched only by title, and the password is never returned.
- Available in Simplified Chinese and English.

It doesn't support several people working on the same post, or deleting posts and pages.

## Install and turn on

Requires protocol 0.1 and framework 0.1.32. Supports SQLite, PostgreSQL, MySQL and MariaDB.

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Writing()])
```

1. Choose where posts are stored: install the Publish plugin to commit to GitHub, or fill in `writing_folder` to write directly to a folder on the server. Without either, the routes return 503.
2. If your site's folders differ from the defaults, change `writing_posts`, `writing_pages`, `writing_images` and `writing_data`.

To stop using it, remove the plugin from the list and restart. Your website isn't affected.

### Show the page

On a site with Plugin Manager, install it from the admin panel and it's ready to use. To add it yourself, put `writing(host)` in the `plugins` of `createKit`:

```js
import writing from 'eavekit-writing-web/page.js'
```

To split the page or connect shortcuts and previews, write it like this. All arguments are optional:

```js
import writing, { createPage, createSays, createStore } from 'eavekit-writing-web/page.js'

const store = createStore(host, { failed, clash })   // how to warn when a draft can't be saved or another window has saved. Without them, the page shows it
const posts = createPage(host, { store, path: '/posts', tabs: ['posts', 'images'], preview, picture })
const facts = createPage(host, { store, path: '/data', tabs: ['desk'], preview, picture })
```

- `store` has `posts`, `data`, `images`, `forms`, `desk` and `editor`, for connecting shortcuts and links: `open(id)` opens a post, `write()` starts a new one, `show('links')` and `show('sponsor')` open that section, and `unsaved()` says whether anything is unsaved or unpublished. The first three throw when something goes wrong.
- `tabs` chooses the sections on a page: `posts`, `images` and `desk` (the site data list, where forms and pages are opened and pages are edited). To lay everything out without the list, use `pages`, `data` and `forms`. Without `tabs`, all sections are on one page. When you split it into two pages, use the same `store` and give each a `path`. If the target page isn't open, it goes there with `host.go`.
- `preview(post)` returns the formatted HTML of the text, or a promise of it, without the title and date. The page inserts what it returns as it is, so remove scripts and the like first.
- `picture(image)` returns the address of a thumbnail. An image has `path` and `url`. Without it, no thumbnails are shown.
- `createSays(store)` returns a description of each action in the audit log: `{ action: record => sentence }`.
- If your site provides `host.emit`, it receives `site.published` whenever something is published or an image is deleted or replaced.
- If you use only the default page, you can also write `writing(host, { store, preview, picture })`.

### Define the fields of site data

Four kinds are built in: links, projects, awards and milestones. Their fields are in `api.py`. If your site's fields differ, pass in your own definition to replace a built-in one:

```python
Writing(data={"links": ("Links", MyLink)})   # file name: (title, pydantic model)
```

### Custom forms

To edit other parts of your site in the admin panel, put a pair of files in `writing_data` in your site's repository. A section appears in the admin panel, with no change to the plugin. `words` is for your site's text. You can choose any other name, in lowercase letters, digits and hyphens.

`name.form.yml` defines what can be edited. The admin panel only reads this file:

```yaml
title: Sponsors
groups:
  - group: Description
    look: note                 # preview style: note is a notice, console is a console. Leave it out for no preview
    fields:
      - { key: open, name: Open, kind: switch }
      - { key: note, name: Text, kind: long, most: 200, help: A sentence or two, default: Thank you }   # default is what the site uses when it's empty. It's only shown as a hint
  - group: Channels
    fields:
      - key: ways
        name: Ways to pay
        kind: list             # can be added to, deleted from and sorted. It can't contain another list
        most: 10
        fields:
          - { key: name, name: Name, kind: line, must: true }           # required
          - { key: image, name: Payment code, kind: image, careful: true }    # replacing it needs identity verified again
          - { key: from, name: From, kind: date }
          - { key: to, name: Until, kind: date, after: from }        # can't be earlier than the field named here
```

There are thirteen kinds of `kind`:

| Type | Description |
|---|---|
| `line`, `long`, `lines` | One line of text, several lines, one sentence on each line |
| `switch` | On or off |
| `url`, `color`, `date` | Web address, color, date |
| `pick` | One choice out of those in `choices` |
| `image` | One image |
| `number` | An integer, stored as a number |
| `when` | A date that can be just a year or a month. Just a year is stored as a number |
| `list` | A list of entries |
| `pixels` | A small picture drawn pixel by pixel |

`pixels` is stored as a few lines of text, with one character for each pixel: `#` solid, `+` translucent, `o` blinking, `.` empty. The largest size is 32 × 32, and nothing is written if it's all empty. `size` is the side length of a new one, 11 by default. Set `color` to the `key` of a color field next to it to draw in that color:

```yaml
- { key: day, name: Color, kind: color }
- { key: icon, name: Icon, kind: pixels, size: 11, color: day }
```

To move a form up, give it a number such as `order: 1`. Smaller numbers come first. If the whole file is a list, use `rows` instead of `groups`:

```yaml
title: Awards
order: 2
rows:
  name: Awards
  most: 200
  fields:
    - { key: date, name: Date, kind: when }
    - { key: name, name: Competition, kind: line, must: true }
```

You can define the fields of links, projects, awards and milestones this way too. If a file such as `links.form.yml` exists, it's used instead of the built-in definition.

How content is saved:

- It's written to `name.yml`, one line for each item, and empty ones aren't written. The admin panel writes only to this file and to newly replaced images.
- Images go in `form/` in the image folder and are stored as URLs. A replaced image gets a new file name, so that no cached old one is shown, and the old and new images are shown side by side before publishing. To show the old one, add `public/assets/image/posts/form/*` to `publish_paths` in the Publish plugin.
- When you edit a list, only the entries you changed are modified, and a comment right above an entry moves with it. A list written on one line as `[…]` is rearranged with one entry on each line.
- A field in a list can't be called `at`, because the admin panel uses that to remember the original position.
- Your site has to treat this content as plain text and escape it itself.
- Give rarely used fields `more: true`, and the admin panel puts them under “More”. It opens automatically if a required field in it is empty or has an error.

### The site data list

Put a `desk.yml` in `writing_data` to define groups and their order. Without it, everything is listed:

```yaml
- group: Often changed                # the first group stands out
  items:
    - sponsor                         # the name of a form
    - words/Notice                    # only one of its groups
    - { go: page:about, name: About } # a page. name is what's shown
    - type:panel                      # pages of one type, where you can create new ones
- group: Rarely changed
  fold: true                          # collapsed by default
  items: [links]
```

Anything not listed goes under “Other”. If you list something that your site doesn't have, the admin panel tells you.

If each record stands for a whole thing, such as a project, put `each` in its form, together with `rows`:

```yaml
title: Projects
each:
  key: id                             # the field that identifies each record
  page: project-{id}                  # the page with its text. Can be created if it doesn't exist
  form: '{id}'                        # the form of the same name belongs to the record too
  lists: { project-pages: project }   # in the lists of other forms, the field that holds this record's key
rows:
  name: Projects
  fields: [{ key: id, name: id, kind: line, must: true }, { key: name, name: Name, kind: line }]
```

In the admin panel, you first choose a record, then edit everything about it and publish it together. What belongs to a record isn't listed separately. Several files are written one after another. If it fails halfway, the earlier files are already published, and clicking again publishes only the rest.

### Special types of pages

If a page has `type` at the top, the admin panel shows extra fields for that type, and the page can be turned off, which writes `draft: true`. Types are defined in `types.yml` in `writing_data`:

```yaml
- type: project                 # starts with a lowercase letter
  name: Project introduction
  help: One page for each project
  fields:                       # written the same way as in forms, without list and careful
    - { key: repo, name: Repository, kind: url }
    - { key: order, name: Position, kind: number }
```

- The admin panel groups them in the order of the file, and sorts each group by `order`, smallest first.
- You can create new ones: choose a type and enter a title and file name (lowercase letters, digits, hyphens). You can't delete them. Turn them off when you no longer need them.
- Nothing is checked when a draft is saved. The definition is checked when you view changes and when you publish. Keys that aren't defined stay as they are.
- `title`, `description`, `type`, `draft`, `updated`, `date`, `abbrlink` and `password` can't be used as field names.
- Without this file, or if a page has no `type`, you can edit only the title, description and text.

## Dependencies

- Install together with: [Safeguards](https://github.com/eavekit/eavekit-plugin-safety) 0.1.x. If your site provides `vault` itself, say so in `site.toml`. Otherwise startup fails with an error that shows how to write it:

```toml
[replace]
"eavekit/eavekit-plugin-safety" = "site"
```

- Works better with: [Publish](https://github.com/eavekit/eavekit-plugin-publish).
- Required: the `vault` capability, from the site or another plugin. `seal(purpose, text)` encrypts, and `open(purpose, sealed)` decrypts and raises `ValueError` if it can't. The purpose is `writing.draft`.
- Optional: the `content` capability from the Publish plugin, described at the top of `files.py`. Without it, files are written directly to `writing_folder`. If that capability has no `listing`, images can't be managed, and without `timed`, posts can't be scheduled. Everything else works.
- Optional: if the site provides `step_up`, replacing payment codes and similar content needs identity verified again. Without it, only the permission is checked.
- Listens for the event `publish.returned(db, post, {path: (content, version_before)})`: when publishing is canceled, the post goes back to drafts.

## Settings

| Key | Name | Default | Description |
|---|---|---|---|
| `writing_folder` | Site folder | Empty | Not needed with the Publish plugin |
| `writing_posts` | Posts folder | `content/posts` | |
| `writing_pages` | Pages folder | `content/pages` | For example “About” or “Changelog” |
| `writing_images` | Image path | `assets/image/posts` | The files are in the matching place under `public/` |
| `writing_data` | Site data folder | `data` | Holds the `.yml` files of links, projects, awards, milestones, site text and other forms |
| `writing_sticky` | Pin field | `sticky` | The front matter field your site uses to pin posts. Leave blank to turn off pinning |
| `writing_hours` | Time zone | 8 | Offset from UTC in hours, from -12 to 14. Used for dates |

## Permissions

| Key | What it allows | Suggested for |
|---|---|---|
| `writing:edit` | Edit posts and site data | The owner |

## API

| Route | Who can call it | What it does |
|---|---|---|
| `GET /admin/posts` | `writing:edit` | Lists posts and drafts. Titles and text can be searched |
| `POST /admin/posts` | `writing:edit` | Creates a draft |
| `GET /admin/posts/{pid}` | `writing:edit` | Returns a post's published content and draft |
| `POST /admin/posts/{pid}/draft` | `writing:edit` | Saves a draft. Returns 409 if another window has saved it |
| `POST /admin/posts/{pid}/discard` | `writing:edit` | Discards a draft |
| `POST /admin/posts/{pid}/images` | `writing:edit` | Adds an image to a draft |
| `GET /admin/posts/{pid}/images/{name}` | `writing:edit` | Shows an image in a draft |
| `GET /admin/posts/{pid}/changes` | `writing:edit` | Shows the changed lines before publishing |
| `POST /admin/posts/{pid}/publish` | `writing:edit` | Publishes the version you've looked at. With `at`, in milliseconds, it's scheduled |
| `GET /admin/posts/{pid}/history` | `writing:edit` | Lists a draft's versions |
| `GET /admin/posts/{pid}/history/{hid}` | `writing:edit` | Shows a version. To restore it, save it as the draft again |
| `GET /admin/pages` | `writing:edit` | Lists pages and special types. Their ID is `page:filename`, which also works in the post routes above |
| `POST /admin/pages` | `writing:edit` | Creates a page of a special type from `type`, `title` and the file name `name`, and saves it as a draft. With an empty `type`, it can only create the text of a record in `each` |
| `GET /admin/images` | `writing:edit` | Lists the images in posts with their size, where they're used and what couldn't be read |
| `POST /admin/images/remove` | `writing:edit` | Deletes unused images, up to 100 at a time. Not allowed if anything couldn't be read |
| `POST /admin/images/replace` | `writing:edit` | Replaces an image. The format has to be the same, and the URL doesn't change |
| `GET /admin/data/{name}` | `writing:edit` | Reads one kind of site data |
| `POST /admin/data/{name}` | `writing:edit` | Writes one kind of site data. With `check=1`, only returns the changes |
| `GET /admin/desk` | `writing:edit` | Returns the site data list: groups, the status of each item and what belongs to other records. With `q`, adds the search results as `found` |
| `GET /admin/forms` | `writing:edit` | Lists the forms that can be edited on the site |
| `GET /admin/forms/{name}` | `writing:edit` | Returns a form's fields, current content and images |
| `POST /admin/forms/{name}` | `writing:edit` | Changes a form. Send only the fields that changed, and an empty value to remove one. A new image is written as `{"new": base64}`, and each entry in a list includes its original `at`. With `check=1`, only returns the changes and the old and new images. Replacing something marked `careful` needs a recent identity check |
| `GET /admin/words` | `writing:edit` | The same as `/admin/forms/words` |
| `POST /admin/words` | `writing:edit` | The same as `/admin/forms/words` |

## Tables

| Table | What it stores | Personal data |
|---|---|---|
| `writing_drafts` | Drafts | Only posts the owner wrote, encrypted |
| `writing_history` | Versions of drafts, deleted together with the draft | Only posts the owner wrote, encrypted |
| `writing_images` | Images newly added to drafts | Yes, images the owner uploaded, not encrypted |

## Disable and remove

Drafts stay in the tables after you disable the plugin, and come back when you install it again. If you no longer need it, publish all drafts and back up first, then drop these three tables.

## Upgrade notes

For what changed in each version, how to upgrade and whether you can roll back, see [CHANGELOG.md](CHANGELOG.md) (Chinese).

## Development

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

[Testing](https://github.com/eavekit/eavekit/blob/main/docs/en/test-a-plugin.md) · [Releasing](https://github.com/eavekit/eavekit/blob/main/docs/release.md) (Chinese)

## License

[Apache-2.0](LICENSE)
