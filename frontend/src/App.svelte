<script>
  let file;
  let brand = 'JD';
  let targetRegion = '';
  let loading = false;
  let error = '';
  let result = null;

  function handleFile(event) {
    file = event.target.files?.[0];
    result = null;
    error = '';
  }

  async function processFile() {
    if (!file) { error = 'Please choose a CSV file first.'; return; }
    loading = true; error = ''; result = null;
    const form = new FormData();
    form.append('file', file);
    form.append('brand', brand);
    form.append('target_region', targetRegion);

    try {
      const response = await fetch('http://localhost:8000/process', { method: 'POST', body: form });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Something went wrong.');
      result = data;
    } catch (err) {
      error = err.message || 'Could not connect to the backend.';
    } finally { loading = false; }
  }

  function downloadCsv() {
    if (!result?.csv) return;
    const blob = new Blob([result.csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `cleaned-leads-${brand.toLowerCase()}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  const labelize = (value) => String(value).replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase());
</script>

<svelte:head><title>Lead Intelligence Studio</title></svelte:head>

<main class="page">
  <section class="hero">
    <div class="hero-copy">
      <p class="eyebrow">Internal Lead Intelligence</p>
      <h1>Cleaner lists.<br />Better outreach.</h1>
      <p class="subtext">Deduplicate, validate email domains, flag risky contacts, measure brand fit, and export an outreach-ready CSV.</p>
    </div>
    <div class="hero-badge"><span>V2</span><small>Accuracy upgrade</small></div>
  </section>

  <section class="panel workspace">
    <div class="section-heading">
      <div><p class="step">01 · Configure</p><h2>Prepare your lead file</h2></div>
      <span class="status-dot">Backend: localhost:8000</span>
    </div>

    <div class="grid two">
      <label><span>Brand scoring mode</span><select bind:value={brand}><option value="JD">Johken Design</option><option value="KCM">Keni Can Math</option><option value="MOL">Moon Onyx Labs</option></select></label>
      <label><span>Target region keyword</span><input bind:value={targetRegion} placeholder="Dubai, Singapore, Orlando…" /></label>
    </div>

    <label class="upload-zone">
      <input type="file" accept=".csv" on:change={handleFile} />
      <span class="upload-icon">↥</span>
      <strong>{file ? file.name : 'Choose a CSV file'}</strong>
      <small>{file ? `${(file.size / 1024).toFixed(1)} KB ready to process` : 'Outscraper exports and manually created CSVs are supported'}</small>
    </label>

    <button class="primary" on:click={processFile} disabled={loading}>
      {loading ? 'Checking domains and scoring leads…' : 'Clean + Verify + Score'}
    </button>
    {#if error}<div class="error">{error}</div>{/if}
  </section>

  {#if result}
    <section class="results">
      <div class="section-heading result-heading"><div><p class="step">02 · Review</p><h2>Lead quality report</h2></div><button class="secondary" on:click={downloadCsv}>Download cleaned CSV</button></div>

      <div class="cards">
        <article><span>Uploaded</span><strong>{result.total_uploaded}</strong></article>
        <article><span>Duplicates</span><strong>{result.duplicates_removed}</strong></article>
        <article><span>Valid</span><strong>{result.valid}</strong></article>
        <article><span>Risky</span><strong>{result.risky}</strong></article>
        <article><span>Invalid</span><strong>{result.invalid}</strong></article>
        <article class="accent"><span>Deliverable</span><strong>{result.deliverable_rate}%</strong></article>
      </div>

      <section class="panel table-panel">
        <div class="table-title"><div><h3>Top lead preview</h3><p>Sorted by lead score. Review risky records before launching outreach.</p></div><span>Average score: {result.average_score}/10</span></div>
        <div class="table-wrap">
          <table>
            <thead><tr>{#each Object.keys(result.preview?.[0] || {}) as key}<th>{labelize(key)}</th>{/each}</tr></thead>
            <tbody>{#each result.preview || [] as row}<tr>{#each Object.entries(row) as [key, value]}<td><span class:status-pill={key === 'email_status'} class:valid={value === 'valid'} class:risky={value === 'risky'} class:invalid={value === 'invalid'}>{value}</span></td>{/each}</tr>{/each}</tbody>
          </table>
        </div>
      </section>

      <details class="panel"><summary>Detected CSV columns</summary><div class="detected">{#each Object.entries(result.detected_columns) as [key, value]}<span><b>{labelize(key)}</b>{value || 'Not detected'}</span>{/each}</div></details>
    </section>
  {/if}
</main>
