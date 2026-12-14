import { test,expect,type Page } from '@playwright/test';
import fs from 'node:fs';
let token='';
async function command(request:any,command:string,args:any={}){const r=await request.post('/api/command',{data:{command,args,token}});const v=await r.json();if(!v.ok)throw new Error(v.error);return v.data;}
async function signIn(page:Page){await page.goto('/');await page.screenshot({path:'docs/screenshots/login.png',fullPage:true});await page.getByLabel('Username',{exact:true}).fill('ui-admin');await page.getByLabel('Password',{exact:true}).fill('UI-test-password-123');await page.getByRole('button',{name:'Sign in',exact:true}).click();await expect(page.getByPlaceholder('Search products by name, SKU or barcode')).toBeVisible();}
test.beforeAll(async({request})=>{const s=await command(request,'status');if(s.needs_setup)await command(request,'setup',{name:'UI Administrator',username:'ui-admin',password:'UI-test-password-123',business_name:'Northside General Store'});const login=await command(request,'login',{username:'ui-admin',password:'UI-test-password-123'});token=login.token;const data=await command(request,'snapshot');if(!data.products.length)await command(request,'demo');fs.mkdirSync('docs/screenshots',{recursive:true});});
test('desktop search, keyboard quantity, split checkout, persisted receipt and return',async({page,request})=>{await signIn(page);const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));await page.getByPlaceholder('Search products by name, SKU or barcode').fill('POS-0001');await page.getByPlaceholder('Search products by name, SKU or barcode').press('Enter');await expect(page.locator('.cart-table')).toContainText('Classic cotton T-shirt');await page.keyboard.press('F4');await page.getByRole('dialog').getByLabel('Quantity',{exact:true}).fill('2');await page.getByRole('button',{name:'Save changes',exact:true}).click();await expect(page.locator('.cart-table tr.selected td').nth(1)).toHaveText('2');await page.screenshot({path:'docs/screenshots/desktop-pos.png',fullPage:true});await page.keyboard.press('F10');await expect(page.getByRole('dialog',{name:'Payment',exact:true})).toBeVisible();await page.getByLabel('Cash amount 1').fill('500');await page.getByRole('button',{name:'Split payment'}).click();await expect(page.getByLabel('Card amount 2')).toHaveValue('498.00');await page.screenshot({path:'docs/screenshots/payment.png',fullPage:true});await page.getByRole('button',{name:'Complete payment',exact:true}).click();await expect(page.getByRole('dialog',{name:'Sale completed'})).toBeVisible();await expect(page.locator('.receipt-paper')).toContainText('998.00');await page.getByRole('button',{name:'Close',exact:true}).click();await expect(page.locator('.sidebar')).toHaveCount(0);await page.getByRole('button',{name:'Manage',exact:true}).click();await expect(page.getByRole('dialog',{name:'Management menu'})).toBeVisible();await page.getByRole('link',{name:'Sales & returns'}).click();await expect(page.getByRole('heading',{name:'Sales & returns',exact:true})).toBeVisible();await page.locator('.sales-scroll tbody tr').first().click();await page.getByRole('button',{name:'Return items'}).click();await page.getByRole('dialog').locator('input[type=number]').first().fill('1');await page.getByLabel('Reason',{exact:true}).fill('UI test return');await page.getByRole('button',{name:'Confirm return'}).click();await expect(page.getByRole('dialog')).toHaveCount(0);await expect(page.locator('.sales-scroll tbody tr').first()).toContainText('partially refunded');expect(errors).toEqual([]);});
test('touch layout, held sales and all management screens render',async({page,request})=>{await signIn(page);await expect(page.locator('.layout-switch')).toHaveCount(0);await page.goto('/#/settings');await page.getByRole('button',{name:'Appearance',exact:true}).click();await page.getByLabel('Default POS layout',{exact:true}).selectOption('touch');await page.getByRole('button',{name:'Save settings',exact:true}).click();await page.goto('/#/');await expect(page.locator('.product-grid')).toBeVisible();await page.locator('.product-card').filter({hasText:'Arabica coffee'}).click();await page.screenshot({path:'docs/screenshots/touch-pos.png',fullPage:true});await page.keyboard.press('F9');await page.getByLabel('Name this sale').fill('UI held order');await page.getByRole('button',{name:'Save changes',exact:true}).click();await expect(page.locator('.cart-table')).not.toContainText('Arabica coffee');await page.getByRole('button',{name:'Held sales',exact:false}).last().click();await page.getByRole('button',{name:/UI held order/}).last().click();await expect(page.locator('.cart-table')).toContainText('Arabica coffee');await command(request,'save_settings',{layout:'desktop'});for(const [path,title] of [['dashboard','Dashboard'],['products','Products'],['categories','Categories'],['inventory','Inventory'],['purchases','Purchases'],['customers','Customers'],['suppliers','Suppliers'],['barcodes','Price tags'],['receipts','Receipts'],['expenses','Expenses'],['reports','Reports'],['users','Users & roles'],['settings','Settings'],['backup','Database backup']]){await page.goto(`/#/${path}`);await expect(page.getByRole('heading',{name:title,exact:true}).first()).toBeVisible();if(['dashboard','products','reports'].includes(path))await page.screenshot({path:`docs/screenshots/${path}.png`,fullPage:true});}});
test('product form, barcode generation, stock adjustment, purchase, reports and backup',async({page,request})=>{await signIn(page);await page.goto('/#/products');await page.getByRole('button',{name:'New product',exact:true}).click();const dialog=page.getByRole('dialog',{name:'New product'});const productName=`UI test product ${Date.now()}`;await dialog.getByLabel('Product name *',{exact:true}).fill(productName);await dialog.getByRole('button',{name:'Generate',exact:true}).click();await dialog.getByRole('button',{name:'Price & tax',exact:true}).click();await dialog.getByLabel('Selling price (including tax)').fill('118');await dialog.getByLabel('Purchase cost (before tax)').fill('60');await dialog.getByLabel('Tax rate (%)').fill('18');await dialog.getByRole('button',{name:'Stock & supplier',exact:true}).click();await dialog.getByLabel('Opening stock',{exact:true}).fill('10');await dialog.getByRole('button',{name:'Save product',exact:true}).click();await expect(dialog).toHaveCount(0);await page.getByPlaceholder('Search name, SKU or barcode…').fill(productName);await expect(page.locator('.data-table tbody')).toContainText(productName);const snap=await command(request,'snapshot');const p=snap.products.find((x:any)=>x.name===productName);expect(p.barcode).toMatch(/^\d{13}$/);await page.goto(`/#/barcodes?product=${p.id}`);await expect(page.locator('.barcode-label')).toHaveCount(1);await expect(page.getByRole('img',{name:`Barcode ${p.barcode}`})).toBeVisible();await page.screenshot({path:'docs/screenshots/labels.png',fullPage:true});await page.goto('/#/inventory');await page.getByPlaceholder('Search inventory…').fill(productName);await page.getByTitle('Adjust stock',{exact:true}).click();await page.getByLabel(/^Quantity change/).fill('-2');await page.getByLabel('Reason',{exact:true}).fill('Stock reconciliation');await page.getByRole('button',{name:'Save adjustment'}).click();await expect(page.getByRole('dialog')).toHaveCount(0);await page.goto('/#/purchases');await page.getByRole('button',{name:'New purchase',exact:true}).click();await page.getByLabel('Supplier',{exact:true}).selectOption(snap.suppliers[0].id);await page.getByLabel('Add product',{exact:true}).selectOption(p.id);await page.getByLabel('Purchase quantity 1').fill('5');await page.getByRole('button',{name:'Confirm purchase',exact:true}).click();await expect(page.getByRole('dialog')).toHaveCount(0);const updated=await command(request,'snapshot');expect(updated.products.find((x:any)=>x.id===p.id).stock).toBe(13000);await page.goto('/#/reports');await page.getByLabel('Report',{exact:true}).selectOption('Tax');await expect(page.locator('.report-paper')).toContainText('5%');await page.goto('/#/backup');await page.getByRole('button',{name:'Create backup',exact:true}).click();await expect(page.getByRole('status')).toContainText('Database backup created');});
test('responsive register and light theme',async({page,request})=>{await signIn(page);await page.setViewportSize({width:1024,height:768});await page.screenshot({path:'docs/screenshots/desktop-1024.png',fullPage:true});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBeTruthy();await command(request,'save_settings',{theme:'light'});await page.reload();await expect(page.locator('html')).toHaveAttribute('data-theme','light');await page.screenshot({path:'docs/screenshots/light-theme.png',fullPage:true});await command(request,'save_settings',{theme:'dark'});});

test('rounds, gift card, void sale, bulk stock, weekly/profit reports, technician & templates', async ({ page, request }) => {
  await signIn(page);

  // Rounds & Gift Card checkout then void sale
  await page.getByPlaceholder('Search products by name, SKU or barcode').fill('POS-0002');
  await page.getByPlaceholder('Search products by name, SKU or barcode').press('Enter');
  await page.keyboard.press('F10');
  await expect(page.getByRole('dialog', { name: 'Payment', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Rounds', exact: true }).click();
  await page.getByRole('button', { name: 'Gift Card', exact: true }).click();
  await page.getByRole('button', { name: 'Complete payment', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Sale completed' })).toBeVisible();
  await page.getByRole('button', { name: 'Close', exact: true }).click();

  await page.goto('/#/sales');
  await page.locator('.sales-scroll tbody tr').first().click();
  await page.getByRole('button', { name: 'Void sale', exact: true }).click();
  await page.getByLabel('Void reason', { exact: true }).fill('Playwright void check');
  await page.getByRole('button', { name: 'Void sale', exact: true }).last().click();
  await expect(page.locator('.sales-scroll tbody tr').first()).toContainText('voided');

  // Weekly & Profit reports
  await page.goto('/#/reports');
  await page.getByLabel('Report', { exact: true }).selectOption('Weekly sales');
  await expect(page.locator('.report-paper')).toContainText('Weekly sales');
  await page.getByLabel('Report', { exact: true }).selectOption('Profit report');
  await expect(page.locator('.report-paper')).toContainText('Profit report');

  // Barcode layout template save
  await page.goto('/#/barcodes');
  await page.getByPlaceholder('Layout name…').fill('Retail 60x40');
  await page.getByTitle('Save layout', { exact: true }).click();
  await expect(page.locator('.template-list')).toContainText('Retail 60x40');

  // Technician role creation in Users & roles
  await page.goto('/#/users');
  await page.getByRole('button', { name: 'New user', exact: true }).click();
  const uname = `tech${Date.now()}`;
  await page.getByLabel('Full name', { exact: true }).fill('Field Technician');
  await page.getByLabel('Username', { exact: true }).fill(uname);
  await page.getByLabel('Password', { exact: true }).fill('Tech-password-123');
  await page.getByLabel('Role', { exact: true }).selectOption('technician');
  await page.getByRole('button', { name: 'Save user', exact: true }).click();
  await expect(page.locator('.data-table tbody')).toContainText(uname);
  const snap = await command(request, 'snapshot');
  expect(snap.users.some((u: any) => u.username === uname && u.role === 'technician')).toBeTruthy();
});

test('no profile navbar, shop id settings, and purchase payment methods with quick-add product', async ({ page }) => {
  await signIn(page);

  // Top profile navbar removed
  await expect(page.locator('.app-header')).toHaveCount(0);

  // Shop ID in Settings -> Business
  await page.goto('/#/settings');
  await page.getByLabel('Shop / Store ID', { exact: true }).fill('SHOP-TEX-09');
  await page.getByRole('button', { name: 'Save settings', exact: true }).click();
  await expect(page.locator('.window-bar')).toContainText('SHOP-TEX-09');

  // Purchase with GPay / UPI and quick-add product button visible
  await page.goto('/#/purchases');
  await page.getByRole('button', { name: 'New purchase', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'New purchase' }).getByRole('button', { name: 'New product', exact: true })).toBeVisible();
  await expect(page.getByLabel('Payment method', { exact: true })).toHaveValue('Cash');
  await page.getByLabel('Payment method', { exact: true }).selectOption('GPay');
  await page.getByLabel('Payment method', { exact: true }).selectOption('Credit');
  await expect(page.getByLabel('Amount paid', { exact: true })).toHaveValue('0');
});

test('login error alert, clear & try again, and forgot password back navigation', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Username', { exact: true }).fill('ui-admin');
  await page.getByLabel('Password', { exact: true }).fill('wrong-password-123');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Incorrect username or password');
  await page.getByRole('button', { name: 'Clear & try again' }).click();
  await expect(page.getByLabel('Password', { exact: true })).toHaveValue('');
  await page.getByRole('button', { name: 'Forgot Password?' }).click();
  await expect(page.getByText('Password Recovery')).toBeVisible();
  await page.getByRole('button', { name: 'Back to Sign in' }).click();
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
});
