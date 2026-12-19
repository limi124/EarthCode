/* Administrative lookup, shared study areas and background download controls. */
let adminCatalog = null;
let downloadDialogOpen = false;

function downloadProgress(task) {
  const p = task.progress || {};
  const parts = [task.state === 'completed' ? '已加入地图' : p.stage || '等待开始'];
  if (p.total) parts.push(`${p.completed || 0} / ${p.total} 块`);
  if (p.bytes) {
    const unit = p.bytes < 1024 * 1024 ? 'KB' : 'MB';
    const divisor = unit === 'KB' ? 1024 : 1024 * 1024;
    const received = (p.bytes / divisor).toFixed(1);
    parts.push(p.total_bytes ? `${received} / ${(p.total_bytes / divisor).toFixed(1)} ${unit}` : `已接收 ${received} ${unit}`);
  }
  return parts.join(' · ');
}

function showDownloadTasks() {
  const container = $('download-list');
  if (!container || !$('dialog').open || !downloadDialogOpen) return;
  const focused = document.activeElement?.id;
  container.replaceChildren();
  const labels = {queued: '排队中', running: '下载中', importing: '正在加入地图', completed: '已完成', failed: '失败', cancelled: '已取消'};
  if (!(state.downloads || []).length) container.append(element('p', '暂无下载任务。', 'hint'));
  for (const task of state.downloads || []) {
    const row = element('section', undefined, 'download-task');
    const heading = element('div', undefined, 'download-task-head');
    heading.append(element('strong', task.name), element('span', labels[task.state], 'hint'));
    row.append(heading);
    const owner = state.threads.find(thread => thread.id === task.thread);
    row.append(element('p', `${owner?.title || '研究对话'} · 第 ${task.attempt} 次尝试`, 'hint'));
    row.append(element('p', task.error || downloadProgress(task), task.error ? 'task-error' : 'hint'));
    if (['queued', 'running', 'importing'].includes(task.state)) {
      const progress = document.createElement('progress');
      progress.max = 1;
      progress.setAttribute('aria-label', `${task.name}下载进度`);
      const p = task.progress || {};
      if (p.total) progress.value = (p.completed || 0) / p.total;
      else if (p.total_bytes) progress.value = p.bytes / p.total_bytes;
      row.append(progress);
    }
    const actions = element('div', undefined, 'form-actions');
    if (['queued', 'running', 'importing'].includes(task.state) || ['failed', 'cancelled'].includes(task.state)) {
      const retry = ['failed', 'cancelled'].includes(task.state);
      const action = button(retry ? '重试' : '取消', retry ? 'refresh' : 'close', async () => {
        action.disabled = true;
        try { await api(`downloads/${task.id}/${retry ? 'retry' : 'cancel'}`, {}); await refresh(); }
        catch (error) { notice(error.message, true); }
        finally { action.disabled = false; }
      });
      action.id = `download-action-${task.id}`;
      action.className = 'quiet bordered';
      actions.append(action);
    }
    if (task.state === 'completed') {
      const view = button('查看图层', 'layers', async () => {
        selected = task.thread;
        activeLayer = task.layers?.[0];
        setView('workspace');
        $('dialog').close();
        await refresh();
      });
      view.className = 'quiet bordered';
      actions.append(view);
    }
    row.append(actions);
    container.append(row);
  }
  if (focused?.startsWith('download-action-')) $(focused)?.focus();
}

function openDownloadTasks() {
  openDialog('下载任务', '<div id="download-list" aria-live="polite"></div>');
  downloadDialogOpen = true;
  showDownloadTasks();
}

function refreshP0(previous) {
  const tasks = state.downloads || [];
  const active = tasks.filter(task => ['queued', 'running', 'importing'].includes(task.state));
  const label = $('downloads-label');
  if (label) label.textContent = active.length ? `下载任务 · ${active.length}` : '下载任务';
  const area = target()?.study_area;
  if ($('study-label')) $('study-label').textContent = area ? `研究区 · ${area.name}` : '设置研究区';
  for (const task of tasks) {
    const old = (previous?.downloads || []).find(item => item.id === task.id);
    if (old && old.state !== task.state && task.state === 'completed') {
      if (task.thread === selected) activeLayer = task.layers?.[0] || activeLayer;
      notice(`${task.name}已完成并加入地图。`);
    } else if (old && old.state !== task.state && task.state === 'failed') {
      notice(`${task.name}下载失败，可在下载任务中查看并重试。`, true);
    }
  }
  showDownloadTasks();
}

async function queueDownload(thread, payload) {
  await api(`threads/${thread.id}/download`, payload);
  await refresh();
  openDownloadTasks();
}

async function openAdminDownload() {
  const thread = target();
  if (!thread) return notice('请先新建研究对话。', true);
  openDialog('下载行政区边界', '<p id="admin-loading" class="hint" role="status">正在加载行政区目录…</p>');
  const loading = $('admin-loading');
  try {
    adminCatalog ||= await api('admin/catalog');
  } catch (error) {
    if (loading.isConnected) {
      loading.textContent = error.message;
      const retry = button('重新加载', 'refresh', openAdminDownload);
      retry.className = 'quiet bordered';
      loading.after(retry);
    }
    return;
  }
  if (!loading.isConnected || !$('dialog').open) return;
  openDialog('下载行政区边界', `<form>
    <label class="field"><span>搜索名称或行政代码</span><input id="admin-query" type="search" placeholder="例如 杭州西湖区、朝阳区、330106" autocomplete="off"></label>
    <label class="field" id="admin-results-field" hidden><span>搜索结果</span><select id="admin-results" size="5" aria-label="行政区搜索结果"></select></label>
    <div class="form-row">
      <label class="field"><span>省 / 直辖市</span><select id="admin-province"></select></label>
      <label class="field"><span>市</span><select id="admin-city"></select></label>
      <label class="field"><span>区 / 县</span><select id="admin-district"></select></label>
    </div>
    <p id="admin-selection" class="hint" role="status"></p>
    <label class="field"><span>下载范围</span><select name="children"><option value="no">所选行政区外边界</option><option value="yes">包含下一级行政区</option></select></label>
    <label class="study-check"><input name="set_study" type="checkbox" checked>设为当前对话研究区</label>
    <p class="hint">来源为阿里云 DataV，边界版本以数据源为准。</p>
    <p id="form-status" class="hint" role="status"></p>
    <div class="form-actions"><button type="submit" class="primary">下载并加入地图</button></div>
  </form>`);
  const form = $('dialog-content').querySelector('form');
  const byCode = new Map(adminCatalog.map(item => [item.code, item]));
  const children = code => adminCatalog.filter(item => item.parent === code);
  const path = item => {
    const names = [item.name];
    for (let parent = byCode.get(item.parent); parent && parent.level !== 'country'; parent = byCode.get(parent.parent)) names.unshift(parent.name);
    return names.join(' / ');
  };
  let selectedCode = '100000';
  function choose(code) {
    selectedCode = code;
    const item = byCode.get(code);
    $('admin-selection').textContent = `已选 ${path(item)} · ${code}`;
    const leaf = children(code).length === 0;
    form.elements.children.options[1].disabled = leaf;
    if (leaf) form.elements.children.value = 'no';
  }
  function populate(select, rows, label) {
    options(select, [['', label], ...rows.map(item => [item.code, item.name])], '');
    select.disabled = !rows.length;
  }
  populate($('admin-province'), children('100000'), '全国');
  populate($('admin-city'), [], '全部');
  populate($('admin-district'), [], '全部');
  function selectProvince() {
    const code = $('admin-province').value || '100000';
    const rows = children(code);
    populate($('admin-city'), rows.filter(item => item.level === 'city'), '全部');
    populate($('admin-district'), rows.filter(item => item.level === 'district'), '全部');
    choose(code);
  }
  $('admin-province').onchange = selectProvince;
  $('admin-city').onchange = () => {
    const code = $('admin-city').value || $('admin-province').value || '100000';
    populate($('admin-district'), children(code).filter(item => item.level === 'district'), '全部');
    choose(code);
  };
  $('admin-district').onchange = () => choose($('admin-district').value || $('admin-city').value || $('admin-province').value || '100000');
  const normalize = value => value.replace(/[省市区县\s/]/g, '');
  $('admin-query').oninput = () => {
    const query = $('admin-query').value.trim();
    $('admin-results-field').hidden = !query;
    const matches = adminCatalog.filter(item => item.code.includes(query) || normalize(path(item)).includes(normalize(query))).slice(0, 60);
    options($('admin-results'), [['', matches.length ? '请选择匹配地区' : '未找到匹配地区'], ...matches.map(item => [item.code, `${path(item)} · ${item.code}`])], '');
  };
  $('admin-results').onchange = () => {
    const item = byCode.get($('admin-results').value);
    if (!item) return;
    const ancestors = [item];
    for (let parent = byCode.get(item.parent); parent; parent = byCode.get(parent.parent)) ancestors.push(parent);
    $('admin-province').value = ancestors.find(row => row.level === 'province')?.code || '';
    selectProvince();
    const city = ancestors.find(row => row.level === 'city');
    if (city) { $('admin-city').value = city.code; $('admin-city').onchange(); }
    if (item.level === 'district') $('admin-district').value = item.code;
    choose(item.code);
  };
  choose(selectedCode);
  bindForm(values => queueDownload(thread, {provider: 'admin', code: selectedCode,
    name: path(byCode.get(selectedCode)), children: values.get('children') === 'yes', set_study: values.has('set_study')}));
}

function openStudyArea() {
  const thread = target();
  if (!thread) return notice('请先新建研究对话。', true);
  const current = thread.study_area;
  const layer = thread.layers.find(item => item.id === activeLayer) || thread.layers.at(-1);
  const initial = current?.bounds || layer?.bounds || [73, 18, 135, 54];
  openDialog('设置研究区', `<form>
    <label class="field"><span>研究区来源</span><select name="source" id="study-source"><option value="box">地图框选 / 经纬度范围</option></select></label>
    <label class="field"><span>研究区名称</span><input name="name" value="${escapeHTML(current?.name || '框选研究区')}" maxlength="80" required></label>
    <div id="study-box">
      <p class="hint">在下方经纬度地图中拖动框选，或填写四至范围。底图范围取自当前研究区或图层。</p>
      <svg id="study-picker" viewBox="0 0 520 250" role="img" aria-label="研究区经纬度框选地图"></svg>
      <div class="form-row">${['west','south','east','north'].map((name, i) => field(['西经界','南纬界','东经界','北纬界'][i], name, 'number')).join('')}</div>
    </div>
    <p id="form-status" class="hint" role="status"></p>
    <div class="form-actions"><button type="button" id="study-clear" class="quiet bordered">清除研究区</button><button class="primary" type="submit">保存研究区</button></div>
  </form>`);
  const form = $('dialog-content').querySelector('form');
  const names = ['west','south','east','north'];
  names.forEach((name, i) => { form.elements[name].value = initial[i]; form.elements[name].step = 'any'; form.elements[name].required = true; });
  for (const item of thread.layers) {
    const option = document.createElement('option');
    option.value = item.id;
    option.textContent = item.kind === 'raster' ? `${item.name}（外接范围）` : `${item.name}（面边界）`;
    form.elements.source.append(option);
  }
  if (current) {
    const option = document.createElement('option');
    option.value = 'current';
    option.textContent = `${current.name}（当前已保存的边界）`;
    form.elements.source.prepend(option);
    form.elements.source.value = 'current';
  }
  form.elements.source.onchange = () => {
    const box = form.elements.source.value === 'box';
    $('study-box').hidden = !box;
    form.elements.name.disabled = !box;
    names.forEach(name => { form.elements[name].disabled = !box; });
  };
  form.elements.source.onchange();
  const svg = $('study-picker');
  const extent = [...initial];
  const centerX = (initial[0]+initial[2])/2;
  const centerY = (initial[1]+initial[3])/2;
  const ratio = 460/205/Math.max(0.1,Math.cos(centerY*Math.PI/180));
  const spanX = Math.max(initial[2]-initial[0], (initial[3]-initial[1])*ratio)*1.08;
  const spanY = spanX/ratio;
  extent[0]=centerX-spanX/2; extent[2]=centerX+spanX/2;
  extent[1]=centerY-spanY/2; extent[3]=centerY+spanY/2;
  const ns = 'http://www.w3.org/2000/svg';
  function shape(name, attributes, text) {
    const node = document.createElementNS(ns, name);
    Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, value));
    if (text) node.textContent = text;
    svg.append(node);
    return node;
  }
  shape('rect', {x: 40, y: 15, width: 460, height: 205, fill: '#F7F8FA', stroke: '#cbd5e1'});
  for (let i=0; i<=4; i++) {
    const x = 40+i*115, y = 15+i*51.25;
    shape('line', {x1:x,y1:15,x2:x,y2:220,stroke:'#e2e8f0'});
    shape('line', {x1:40,y1:y,x2:500,y2:y,stroke:'#e2e8f0'});
    shape('text', {x,y:240,'text-anchor':'middle','font-size':10,fill:'#434B57'}, (extent[0]+i*(extent[2]-extent[0])/4).toFixed(2));
    shape('text', {x:35,y:y+3,'text-anchor':'end','font-size':10,fill:'#434B57'}, (extent[3]-i*(extent[3]-extent[1])/4).toFixed(2));
  }
  const selection = shape('rect', {x:40,y:15,width:460,height:205,fill:'#1D4ED8','fill-opacity':0.15,stroke:'#1D4ED8'});
  function reflectBounds() {
    const values = names.map(name => Number(form.elements[name].value));
    if (!values.every(Number.isFinite)) return;
    const x = 40 + (values[0]-extent[0])/(extent[2]-extent[0])*460;
    const y = 15 + (extent[3]-values[3])/(extent[3]-extent[1])*205;
    const width = (values[2]-values[0])/(extent[2]-extent[0])*460;
    const height = (values[3]-values[1])/(extent[3]-extent[1])*205;
    Object.entries({x,y,width:Math.max(0,width),height:Math.max(0,height)}).forEach(([key,value]) => selection.setAttribute(key,value));
  }
  names.forEach(name => { form.elements[name].oninput = reflectBounds; });
  reflectBounds();
  if (current) {
    api(`threads/${thread.id}/study-geometry`).then(geometry => {
      if (!svg.isConnected || !geometry) return;
      const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates;
      const x = lon => 40+(lon-extent[0])/(extent[2]-extent[0])*460;
      const y = lat => 15+(extent[3]-lat)/(extent[3]-extent[1])*205;
      const d = polygons.flatMap(polygon => polygon.map(ring => ring.map((point,i) => `${i ? 'L' : 'M'}${x(point[0])},${y(point[1])}`).join(' ')+' Z')).join(' ');
      const outline = shape('path', {d,fill:'#94a3b8','fill-opacity':0.2,stroke:'#64748b','stroke-width':1,'fill-rule':'evenodd','pointer-events':'none'});
      svg.insertBefore(outline,selection);
    }).catch(error => { if (svg.isConnected) setStatus(error.message); });
  }
  let start;
  function point(event) {
    const rect = svg.getBoundingClientRect();
    return [Math.max(40,Math.min(500,(event.clientX-rect.left)*520/rect.width)),Math.max(15,Math.min(220,(event.clientY-rect.top)*250/rect.height))];
  }
  svg.onpointerdown = event => { start = point(event); svg.setPointerCapture(event.pointerId); };
  svg.onpointermove = event => {
    if (!start) return;
    const end = point(event), x = Math.min(start[0],end[0]), y = Math.min(start[1],end[1]);
    const w = Math.abs(end[0]-start[0]), h = Math.abs(end[1]-start[1]);
    Object.entries({x,y,width:w,height:h}).forEach(([key,value]) => selection.setAttribute(key,value));
    const lon = x => extent[0]+(x-40)/460*(extent[2]-extent[0]);
    const lat = y => extent[3]-(y-15)/205*(extent[3]-extent[1]);
    [lon(x),lat(y+h),lon(x+w),lat(y)].forEach((value,i) => form.elements[names[i]].value = value.toFixed(6));
  };
  svg.onpointerup = svg.onpointercancel = () => { start = null; };
  $('study-clear').disabled = !current;
  $('study-clear').onclick = async () => {
    try { await api(`threads/${thread.id}/study-area`, {clear:true}); $('dialog').close(); await refresh(); }
    catch (error) { setStatus(error.message); }
  };
  bindForm(async values => {
    if (values.get('source') === 'current') { $('dialog').close(); return; }
    const payload = values.get('source') === 'box'
      ? {name:values.get('name'),bbox:names.map(name => Number(values.get(name)))}
      : {layer:values.get('source')};
    await api(`threads/${thread.id}/study-area`, payload);
    $('dialog').close();
    await refresh();
    notice('研究区已保存，后续下载和对话任务将沿用。');
  });
}

function openDownload(mode) {
  const thread = target();
  if (!thread) return notice('请先新建研究对话。', true);
  const osm = mode === 'osm';
  const names = ['west','south','east','north'];
  const presets = osm
    ? [['杭州西湖',[120.125,30.232,120.160,30.260]],['上海陆家嘴',[121.488,31.228,121.515,31.248]],['北京中关村',[116.305,39.975,116.328,39.992]]]
    : [['四川贡嘎山区',[102.100,29.000,102.600,29.360]],['云南玉龙雪山',[100.120,27.020,100.320,27.200]],['浙江天目山',[119.350,30.280,119.550,30.420]]];
  const box = thread.study_area?.bounds || presets[0][1];
  openDialog(osm ? '获取 OSM 矢量数据' : '下载高程 DEM', `<form>
    <label class="field"><span>数据集</span><select name="source">${osm
      ? '<option value="roads">道路</option><option value="buildings">建筑轮廓</option><option value="water">水系</option>'
      : '<option value="terrain">公开 DEM · Mapzen Terrain Tiles</option><option value="copernicus">Copernicus GLO-30 · GEE</option><option value="nasadem">NASADEM · GEE</option><option value="srtm">SRTM · GEE</option>'}</select></label>
    ${thread.study_area ? `<label class="study-check"><input name="use_study" type="checkbox" checked>沿用研究区 ${escapeHTML(thread.study_area.name)}</label>` : '<p class="hint">可先在左侧设置研究区，后续下载会自动沿用。</p>'}
    <div class="form-row">${names.map((name,i) => field(['西经界','南纬界','东经界','北纬界'][i],name,'number')).join('')}</div>
    <button type="button" class="quiet bordered" id="download-layer-bounds">使用当前图层范围</button>
    <div class="bbox-presets">${presets.map(([label],i) => `<button type="button" class="preset-chip" data-download-preset="${i}">${label}</button>`).join('')}</div>
    ${osm ? '' : '<div id="download-scale" hidden>' + field('像元尺寸（米）','scale','number') + '<p class="hint">GEE 将自动分块下载并拼接，重试时复用已完成分块。</p></div>'}
    ${osm ? '' : '<button type="button" class="quiet bordered" id="download-gee-settings">GEE 配置</button>'}
    <p id="form-status" class="hint" role="status"></p>
    <div class="form-actions"><button type="submit" class="primary">开始后台下载</button></div>
  </form>`);
  const form = $('dialog-content').querySelector('form');
  names.forEach((name,i) => { form.elements[name].value=box[i]; form.elements[name].step='any'; form.elements[name].required=true; });
  function toggle() { names.forEach(name => { form.elements[name].disabled = !!form.elements.use_study?.checked; }); }
  if (form.elements.use_study) form.elements.use_study.onchange = toggle;
  toggle();
  form.querySelectorAll('[data-download-preset]').forEach(button => {
    button.onclick = () => {
      if (form.elements.use_study) form.elements.use_study.checked = false;
      toggle();
      names.forEach((name,i) => { form.elements[name].value = presets[Number(button.dataset.downloadPreset)][1][i]; });
    };
  });
  const layer = thread.layers.find(item => item.id === activeLayer);
  $('download-layer-bounds').disabled = !layer;
  $('download-layer-bounds').onclick = () => {
    if (form.elements.use_study) form.elements.use_study.checked = false;
    toggle();
    names.forEach((name,i) => { form.elements[name].value = layer.bounds[i]; });
  };
  if (!osm) {
    $('download-gee-settings').onclick = openGeeSettings;
    form.elements.scale.value=30;
    form.elements.scale.min=0.01;
    form.elements.scale.step='any';
    form.elements.source.onchange=() => { $('download-scale').hidden=form.elements.source.value==='terrain'; };
  }
  bindForm(values => {
    const product=values.get('source');
    const useStudy=values.has('use_study');
    return queueDownload(thread, {provider:osm?'osm':product==='terrain'?'terrain':'gee',product,
      name:form.elements.source.selectedOptions[0].textContent, use_study:useStudy,
      bbox:useStudy?thread.study_area.bounds:names.map(name=>Number(values.get(name))),scale:Number(values.get('scale')||30)});
  });
}
