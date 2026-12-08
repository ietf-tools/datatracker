// A stand-in for Django that serves the fixtures, so the e2e tests do not need a running
// Datatracker. The Nuxt server fetches its anonymous data from here during server-side rendering.
import { readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import {
  API_GROUP_MENU_PATH,
  API_HOME_PATH,
  API_MY_HEADER_PATH,
  API_SITE_PATH,
  DOC_SEARCH_SUGGESTIONS_PATH,
  STATUS_LATEST_PATH
} from '../../app/utils/urls.ts'
import { HTTP_STATUS } from '../../app/utils/http.ts'

const readFixtureFile = (name: string): string => readFileSync(new URL(`../../fixtures/${name}`, import.meta.url), 'utf8')

const responses: Record<string, string> = {
  [API_SITE_PATH]: readFixtureFile('site.json'),
  [API_GROUP_MENU_PATH]: readFixtureFile('group-menu.json'),
  [API_HOME_PATH]: readFixtureFile('home.json'),
  [API_MY_HEADER_PATH]: readFixtureFile('my-header.anonymous.json'),
  [STATUS_LATEST_PATH]: JSON.stringify({ hasMessage: false }),
  [DOC_SEARCH_SUGGESTIONS_PATH]: JSON.stringify([{ id: 1, url: '/doc/rfc9000/', text: 'RFC9000' }])
}

const port = Number(process.env.MOCK_DJANGO_PORT)
if (!port) {
  throw new Error('Set MOCK_DJANGO_PORT')
}

const JSON_HEADERS = { 'content-type': 'application/json' }

// Tests read how often each path was requested, to check what the Nuxt server caches.
const hits: Record<string, number> = {}

createServer((request, response) => {
  const path = new URL(request.url ?? '/', 'http://mock').pathname
  if (path === '/__hits') {
    response.writeHead(HTTP_STATUS.ok, JSON_HEADERS)
    response.end(JSON.stringify(hits))
    return
  }
  if (path === '/__reset') {
    for (const key of Object.keys(hits)) delete hits[key]
    response.writeHead(HTTP_STATUS.noContent).end()
    return
  }
  hits[path] = (hits[path] ?? 0) + 1
  const body = responses[path]
  response.writeHead(body === undefined ? HTTP_STATUS.notFound : HTTP_STATUS.ok, JSON_HEADERS)
  response.end(body ?? JSON.stringify({ detail: 'Not mocked' }))
}).listen(port, () => console.log(`Mock Django on ${port}`))
