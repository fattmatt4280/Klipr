/**
 * @file 如果用户直接访问 www.capcutw.us，则重定向到 www.capcut.com
 * @description 通过 SCM 构建上传 JS 产物到 TTP CDN，再通过 www.capcutw.us 的 TLB 配置，将该 JS 产物插入到 html 中
 */

/** 对部分路径进行豁免，可直接通过 www.capcutw.us 访问 */
const REDIRECT_EXCLUDE_PATHS = [
  '/magic/eco/runtime/release/7631792035678948104',
  '/magic/eco/runtime/release/7634513458198285074',
  '/magic/eco/runtime/release/7634523268368403207',
  '/magic/eco/runtime/release/7634526084045966088',
  '/magic/eco/runtime/release/7634526084045966088',
  '/magic/eco/runtime/release/7634516274253712136',
  '/magic/eco/runtime/release/7634517954336246546',
  '/magic/eco/runtime/release/7634520623561100039',
  '/magic/eco/runtime/release/7634523320194059015',
  '/magic/eco/runtime/release/7634524494728055560',
  '/magic/eco/runtime/release/7634520949580401416',
  '/magic/eco/runtime/release/7634519962006653714',
  '/magic/eco/runtime/release/7634522292736117512',
  '/magic/eco/runtime/release/7634522834538171154',
  '/magic/eco/runtime/release/7634525605106912007',
  '/magic/eco/runtime/release/7634526041427512071'
];

function validateAndRedirect() {
  if (typeof location === 'undefined') {
    return;
  }

  if (REDIRECT_EXCLUDE_PATHS.some((path) => location.pathname.includes(path))) {
    return;
  }

  if (location.hostname !== 'www.capcutw.us') {
    return;
  }

  location.href = 'https://www.capcut.com/';
}

validateAndRedirect();
