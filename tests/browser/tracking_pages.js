// Uses a throwaway Windows DPAPI profile and intercepts all requests locally.
// No real certificate, network access, camera or system trust installation.
const { chromium } = require('playwright');
const { execFileSync } = require('node:child_process');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

async function verify() {
  const output = execFileSync(process.env.PYTHON || 'python', ['-c', `
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from tools.tracking_ca import DER, _builder, _name, issue
from tools.tracking_transfer import certificate_url
with tempfile.TemporaryDirectory() as d:
    folder = Path(d)
    root = issue(folder, folder, ["192.168.1.4"])
    print(certificate_url(root.public))
# A root as the first lab made it: a phone would trust it for any site.
key = ec.generate_private_key(ec.SECP256R1())
now = datetime.now(UTC)
name = _name("Game Remote Tracking CA 0BADF00D")
free = _builder(name, key, now, now + timedelta(days=9)).sign(key, hashes.SHA256())
print(certificate_url(free.public_bytes(DER)))
`], { encoding: 'utf8', windowsHide: true }).trim();
  const [fixture, unlimited] = output.split(/\s+/);

  const base = 'https://godsfear.github.io/game-remote/';
  assert.ok(fixture.startsWith(base + '#v1.'));
  const original = Buffer.from(new URL(fixture).hash.split('.')[1], 'base64url');
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true });
    page.setDefaultTimeout(6000);
    const errors = [], requests = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.route('**/*', route => {
      const url = route.request().url();
      requests.push(url);
      if (url !== base) return route.abort();
      return route.fulfill({
        path: path.resolve('tools/tracking_pages/index.html'), contentType: 'text/html'
      });
    });

    await page.goto(fixture);
    await page.waitForSelector('#save');
    const [download] = await Promise.all([page.waitForEvent('download'), page.click('#save')]);
    assert.deepEqual(fs.readFileSync(await download.path()), original);
    assert.match(download.suggestedFilename(), /^GameRemote-[0-9A-F]{8}\.crt$/);
    assert.equal(page.url(), base);
    console.log('OK fingerprint, CA profile, signature, URL cleanup and exact .crt bytes');

    assert.equal(await page.isVisible('#finish'), false);
    const routes = {
      xiaomi: 'Отпечатки, данные лица и защита устройства',
      samsung: 'Другие параметры безопасности',
      pixel: 'Дополнительные настройки безопасности',
      huawei: 'Другие настройки',
      oppo: 'Установить сертификаты из хранилища',
      oneplus: 'Безопасность системы',
      motorola: 'Дополнительно',
      other: 'Введите «сертификат»',
    };
    for (const [brand, step] of Object.entries(routes)) {
      await page.selectOption('#brand', brand);
      assert.equal(await page.isVisible('#system'), brand === 'xiaomi');
      const steps = await page.locator('#path li').allTextContents();
      assert.ok(steps.includes(step), brand);
      assert.match(steps.at(-1), /центр.*ЦС/);
      assert.equal(await page.innerText('#file'), download.suggestedFilename());
      assert.match(await page.innerText('#finish'), /Установил, к QR-коду/);
      if (brand === 'xiaomi') {
        await page.selectOption('#system', 'miui');
        assert.equal(await page.innerText('#path li:first-child'), 'Пароли и безопасность');
        assert.ok(!(await page.innerText('#path')).includes(step));
      }
    }
    await page.click('#guide summary');
    assert.match(await page.innerText('#guide details'), /шифрование/);
    await page.setViewportSize({width: 320, height: 640});
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    console.log('OK all phone guides, Xiaomi system switch, verified filename and narrow layout');

    const altered = Buffer.from(original);
    altered[altered.length - 1] ^= 1;
    const digest = crypto.createHash('sha256').update(altered).digest('base64url');
    for (const invalid of [
      base + '#v1.' + original.toString('base64url') + '.' + digest,
      base + '#v1.' + altered.toString('base64url') + '.' + digest,
      base + '#v1.abc.def', base + '#pair=wrong', unlimited,
    ]) {
      await page.goto(invalid);
      await page.waitForSelector('#error');
      assert.equal(await page.isVisible('#save'), false);
      assert.equal(await page.isVisible('#guide'), false);
      assert.equal(await page.getAttribute('#save','href'), null);
    }
    await page.reload();
    await page.waitForSelector('#notice');
    assert.equal(await page.isVisible('#save'), false);
    await page.selectOption('#brand', 'other');
    assert.equal(await page.innerText('#file'), 'проверенный файл .crt');
    assert.equal(await page.isVisible('#finish'), true);
    assert.deepEqual(errors, []);
    assert.ok(requests.length && requests.every(url => url === base));
    console.log('OK bad digest, altered signature, unlimited root, malformed and empty links, no extra requests');
  } finally {
    await browser.close();
  }
}
verify().catch(e => { console.error(e); process.exitCode = 1; });
