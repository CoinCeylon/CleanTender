"""Run against a running TEST profile only. No writes or chain transactions.
Install playwright and its Chromium browser separately; see docs/APEX-UPDATE.md.
"""
import os
import urllib.request
import json
from playwright.sync_api import sync_playwright, expect

WEB=os.environ.get('CT_BROWSER_URL','http://localhost:3001').rstrip('/')
API=os.environ.get('CT_BROWSER_API','http://localhost:8001').rstrip('/')
with urllib.request.urlopen(API+'/config/chain',timeout=5) as response:
    cfg=json.load(response)
assert cfg['profile']=='test' and not cfg['demo_accounts_enabled'], 'Only the isolated test profile is supported'
with sync_playwright() as p:
    browser=p.chromium.launch()
    context=browser.new_context(viewport={'width':1440,'height':900},reduced_motion='reduce')
    page=context.new_page()
    page.goto(WEB+'/login')
    expect(page.get_by_label('Email address')).to_be_visible()
    expect(page.get_by_text('Explore local demo profiles')).to_have_count(0)
    page.get_by_label('Appearance').select_option('dark')
    expect(page.locator('html')).to_have_attribute('data-theme','dark')
    page.reload()
    expect(page.locator('html')).to_have_attribute('data-theme','dark')
    for width in (320,390,768,1440):
        page.set_viewport_size({'width':width,'height':900})
        for route in ('/','/tenders','/login','/help','/about'):
            page.goto(WEB+route)
            expect(page.locator('main').first).to_be_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 2'), f'Horizontal overflow: {route} at {width}'
    page.goto(WEB+'/guide/admin')
    expect(page.get_by_text('Explore local demo profiles')).to_have_count(0)
    context.close();browser.close()
print('Public route, theme and responsive smoke checks passed.')
