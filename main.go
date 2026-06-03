package main

import (
	"encoding/csv"
	"fmt"
	"io"
	"math/rand"
	"net/http"
	"net/url"
	"os"
	"regexp"
	"strings"
	"sync"
	"time"

	"github.com/PuerkitoBio/goquery"
)

// ==============================
// SETTINGS
// ==============================
const (
	MaxThreads  = 20
	MaxDepth    = 3
	TargetCount = 100000
	OutputFile  = "engineering_emails.csv"
	MaxQueue    = 5000
	SaveEvery   = 200
)

// ==============================
// HEADERS
// ==============================
var headers = []string{
	"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/145.0.0.0 Safari/537.36",
	"Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/144.0.0.0 Safari/537.36",
	"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/143.0.0.0 Safari/537.36",
	"Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0",
	"Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) AppleWebKit/605.1.15 Safari/605.1.15",
}

// ==============================
// ENGINEERING KEYWORDS
// ==============================
var engKeywords = []string{
	// English
	"engineering", "engineer", "technology", "technical",
	"computer", "computing", "electrical", "mechanical",
	"civil", "chemical", "software", "information",
	"faculty", "staff", "professor", "lecturer", "research",
	"aerospace", "biomedical", "environmental", "industrial",
	"materials", "petroleum", "robotics", "automation",
	"artificial intelligence", "data science", "cybersecurity",
	"network", "embedded", "electronics", "telecommunication",
	// Chinese
	"工程", "学院", "系", "教授", "教师",
	"计算机", "电子", "电气", "机械", "土木",
	"信息", "自动化", "人工智能", "工学", "技术",
	"理工", "电信", "化工", "航空", "航天",
	"材料", "能源", "通信", "网络", "软件",
	"数据", "机器人", "控制", "制造", "研究所",
}

// ==============================
// START URLS
// ==============================
var startURLs = []string{
	"https://english.bit.edu.cn/Faculty/index.htm",
"https://www.scut.edu.cn/en/",
"https://en.njust.edu.cn/",
"https://en.nuaa.edu.cn/",
"https://en.xjtu.edu.cn/",
"https://en.cqu.edu.cn/",
"https://www.dlut.edu.cn/en/",
"https://en.hnu.edu.cn/",
"https://en.neu.edu.cn/",
"https://www.lzu.edu.cn/en/",
"https://www.ukm.my/engineering/",
"https://www.usm.my/index.php/en/",
"https://www.upm.edu.my/",
"https://www.mmu.edu.my/",
"https://www.unikl.edu.my/",
"https://www.utmspace.edu.my/",
"https://www.taylors.edu.my/",
"https://www.sunway.edu.my/",
"https://www.nus.edu.sg/engineering",
"https://www.ntu.edu.sg/engineering",
"https://www.iitm.ac.in/",
"https://www.iitb.ac.in/",
"https://www.nitt.edu/",
"https://www.annauniv.edu/",
"https://www.iisc.ac.in/",
}

// ==============================
// GLOBAL STATE
// ==============================
var (
	emailSet   = make(map[string]bool)
	visitedSet = make(map[string]bool)
	records    []Record
	mu         sync.Mutex
	emailRegex = regexp.MustCompile(`[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}`)
)

// ==============================
// RECORD STRUCT
// ==============================
type Record struct {
	Email      string
	Faculty    string
	Department string
	SourceURL  string
}

// ==============================
// QUEUE ITEM
// ==============================
type QueueItem struct {
	URL   string
	Depth int
}

// ==============================
// LOAD EXISTING EMAILS
// ==============================
func loadExistingEmails() {
	f, err := os.Open(OutputFile)
	if err != nil {
		fmt.Printf("📄 No existing CSV — will create: %s\n\n", OutputFile)
		return
	}
	defer f.Close()

	reader := csv.NewReader(f)
	// Skip header
	reader.Read()
	count := 0
	for {
		row, err := reader.Read()
		if err == io.EOF {
			break
		}
		if err != nil || len(row) == 0 {
			continue
		}
		email := strings.ToLower(strings.TrimSpace(row[0]))
		emailSet[email] = true
		count++
	}
	fmt.Printf("📂 Loaded %d existing emails from %s\n\n", count, OutputFile)
}

// ==============================
// IS VALID EMAIL
// ==============================
func isValidEmail(email string) bool {
	badWords := []string{
		"info@", "admin@", "contact@", "support@",
		"webmaster@", "noreply@", "no-reply@",
		"help@", "news@", "office@",
	}
	for _, b := range badWords {
		if strings.Contains(email, b) {
			return false
		}
	}
	return strings.Contains(email, ".edu") ||
		strings.Contains(email, ".ac.") ||
		strings.Contains(email, ".edu.cn") ||
		strings.Contains(email, ".edu.my")
}

// ==============================
// IS ENGINEERING PAGE
// ==============================
func isEngineeringPage(text string) bool {
	textLower := strings.ToLower(text)
	for _, k := range engKeywords {
		if strings.Contains(textLower, strings.ToLower(k)) {
			return true
		}
	}
	return false
}

// ==============================
// RANDOM HEADER
// ==============================
func randomHeader() string {
	return headers[rand.Intn(len(headers))]
}

// ==============================
// FETCH PAGE
// ==============================
func fetchPage(pageURL string) (string, error) {
	var lastErr error
	for attempt := 0; attempt < 3; attempt++ {
		client := &http.Client{Timeout: 10 * time.Second}
		req, err := http.NewRequest("GET", pageURL, nil)
		if err != nil {
			return "", err
		}
		req.Header.Set("User-Agent", randomHeader())
		req.Header.Set("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")
		req.Header.Set("Accept-Language", "en-US,en;q=0.5")

		resp, err := client.Do(req)
		if err != nil {
			lastErr = err
			time.Sleep(time.Duration(attempt+1) * time.Second)
			continue
		}
		defer resp.Body.Close()

		if resp.StatusCode == 429 {
			// Rate limited
			time.Sleep(time.Duration(2*(attempt+1)) * time.Second)
			continue
		}
		if resp.StatusCode != 200 {
			return "", fmt.Errorf("status %d", resp.StatusCode)
		}

		body, err := io.ReadAll(resp.Body)
		if err != nil {
			lastErr = err
			continue
		}
		return string(body), nil
	}
	return "", lastErr
}

// ==============================
// EXTRACT EMAILS
// ==============================
func extractEmails(html string) []string {
	found := make(map[string]bool)

	// Regex on raw HTML
	matches := emailRegex.FindAllString(html, -1)
	for _, e := range matches {
		e = strings.ToLower(strings.TrimSpace(e))
		if isValidEmail(e) {
			found[e] = true
		}
	}

	// mailto links via goquery
	doc, err := goquery.NewDocumentFromReader(strings.NewReader(html))
	if err == nil {
		doc.Find("a[href]").Each(func(_ int, s *goquery.Selection) {
			href, _ := s.Attr("href")
			if strings.HasPrefix(href, "mailto:") {
				e := strings.TrimPrefix(href, "mailto:")
				if idx := strings.Index(e, "?"); idx != -1 {
					e = e[:idx]
				}
				e = strings.ToLower(strings.TrimSpace(e))
				if isValidEmail(e) {
					found[e] = true
				}
			}
		})
	}

	result := make([]string, 0, len(found))
	for e := range found {
		result = append(result, e)
	}
	return result
}

// ==============================
// GET FACULTY AND DEPT
// ==============================
func getFacultyDept(html string, pageURL string) (string, string) {
	doc, err := goquery.NewDocumentFromReader(strings.NewReader(html))
	if err != nil {
		return "Unknown Faculty", "Unknown Department"
	}

	title := strings.TrimSpace(doc.Find("title").Text())
	h1    := strings.TrimSpace(doc.Find("h1").First().Text())
	h2    := strings.TrimSpace(doc.Find("h2").First().Text())
	h3    := strings.TrimSpace(doc.Find("h3").First().Text())

	faculty := h1
	if faculty == "" {
		faculty = h2
	}
	if faculty == "" {
		faculty = title
	}
	if faculty == "" {
		faculty = "Unknown Faculty"
	}

	// Clean up title suffixes
	if idx := strings.Index(faculty, "|"); idx != -1 {
		faculty = strings.TrimSpace(faculty[:idx])
	}

	dept := ""
	if h2 != "" && h2 != faculty {
		dept = h2
	} else if h3 != "" && h3 != faculty {
		dept = h3
	} else {
		// Fall back to URL segment
		parsed, err := url.Parse(pageURL)
		if err == nil {
			parts := strings.Split(strings.Trim(parsed.Path, "/"), "/")
			if len(parts) > 0 {
				last := parts[len(parts)-1]
				last = strings.ReplaceAll(last, "-", " ")
				last = strings.ReplaceAll(last, "_", " ")
				dept = strings.Title(last)
			}
		}
	}
	if dept == "" {
		dept = "Unknown Department"
	}

	if len(faculty) > 100 {
		faculty = faculty[:100]
	}
	if len(dept) > 100 {
		dept = dept[:100]
	}

	return faculty, dept
}

// ==============================
// EXTRACT LINKS
// ==============================
func extractLinks(html string, baseURL string) []string {
	parsed, err := url.Parse(baseURL)
	if err != nil {
		return nil
	}
	domain := parsed.Hostname()

	doc, err := goquery.NewDocumentFromReader(strings.NewReader(html))
	if err != nil {
		return nil
	}

	linkSet := make(map[string]bool)

	doc.Find("a[href]").Each(func(_ int, s *goquery.Selection) {
		href, exists := s.Attr("href")
		if !exists || href == "" {
			return
		}
		if strings.HasPrefix(href, "mailto:") ||
			strings.HasPrefix(href, "javascript:") {
			return
		}

		abs, err := parsed.Parse(href)
		if err != nil {
			return
		}

		full := abs.String()
		text := s.Text()

		if abs.Hostname() == domain &&
			!strings.Contains(full, "#") &&
			isEngineeringPage(full+" "+text) {
			linkSet[full] = true
		}
	})

	links := make([]string, 0, len(linkSet))
	for l := range linkSet {
		links = append(links, l)
	}
	return links
}

// ==============================
// SAVE PROGRESS
// ==============================
func saveProgress() {
	mu.Lock()
	defer mu.Unlock()

	if len(records) == 0 {
		return
	}

	fileExists := false
	if _, err := os.Stat(OutputFile); err == nil {
		fileExists = true
	}

	f, err := os.OpenFile(OutputFile, os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0644)
	if err != nil {
		fmt.Printf("⚠ Could not save: %v\n", err)
		return
	}
	defer f.Close()

	writer := csv.NewWriter(f)
	defer writer.Flush()

	// Write header if new file
	if !fileExists {
		writer.Write([]string{"Email", "Faculty", "Department", "Source URL"})
	}

	for _, r := range records {
		writer.Write([]string{r.Email, r.Faculty, r.Department, r.SourceURL})
	}

	fmt.Printf("  💾 Saved — %d total emails\n", len(emailSet))
	records = nil
}

// ==============================
// SCRAPE PAGE
// ==============================
func scrapePage(item QueueItem) []QueueItem {
	pageURL := item.URL
	depth   := item.Depth

	// Check visited and target
	mu.Lock()
	if visitedSet[pageURL] || len(emailSet) >= TargetCount {
		mu.Unlock()
		return nil
	}
	visitedSet[pageURL] = true
	mu.Unlock()

	html, err := fetchPage(pageURL)
	if err != nil || html == "" {
		return nil
	}

	if !isEngineeringPage(html) {
		return nil
	}

	// Extract emails
	found          := extractEmails(html)
	faculty, dept  := getFacultyDept(html, pageURL)

	mu.Lock()
	newCount := 0
	for _, e := range found {
		if !emailSet[e] {
			emailSet[e] = true
			records = append(records, Record{
				Email:      e,
				Faculty:    faculty,
				Department: dept,
				SourceURL:  pageURL,
			})
			newCount++
		}
	}
	total := len(emailSet)
	shouldSave := len(records) >= SaveEvery
	mu.Unlock()

	if newCount > 0 {
		fmt.Printf("  📧 +%d new | Total: %d | %s\n",
			newCount, total, truncate(pageURL, 60))
	}

	if shouldSave {
		saveProgress()
	}

	// Extract next links
	var nextItems []QueueItem
	if depth < MaxDepth {
		links := extractLinks(html, pageURL)
		for _, l := range links {
			mu.Lock()
			alreadyVisited := visitedSet[l]
			mu.Unlock()
			if !alreadyVisited {
				nextItems = append(nextItems, QueueItem{URL: l, Depth: depth + 1})
			}
		}
	}

	return nextItems
}

// ==============================
// TRUNCATE STRING
// ==============================
func truncate(s string, n int) string {
	if len(s) <= n {
		return s
	}
	return s[:n] + "..."
}

// ==============================
// MAIN RUN
// ==============================
func run() {
	queue := make([]QueueItem, 0, len(startURLs))
	for _, u := range startURLs {
		queue = append(queue, QueueItem{URL: u, Depth: 0})
	}

	fmt.Printf("🎯 Target  : %d engineering emails\n", TargetCount)
	fmt.Printf("🌐 URLs    : %d start URLs\n", len(startURLs))
	fmt.Printf("⚡ Threads : %d\n", MaxThreads)
	fmt.Printf("🔍 Depth   : %d\n\n", MaxDepth)

	sem := make(chan struct{}, MaxThreads)
	var wg sync.WaitGroup

	for len(queue) > 0 {
		mu.Lock()
		reachedTarget := len(emailSet) >= TargetCount
		mu.Unlock()

		if reachedTarget {
			fmt.Printf("\n🎯 Reached target of %d emails!\n", TargetCount)
			break
		}

		// Take batch
		batchSize := MaxThreads
		if len(queue) < batchSize {
			batchSize = len(queue)
		}
		batch := queue[:batchSize]
		queue = queue[batchSize:]

		resultChan := make(chan []QueueItem, len(batch))

		for _, item := range batch {
			wg.Add(1)
			sem <- struct{}{}
			go func(it QueueItem) {
				defer wg.Done()
				defer func() { <-sem }()
				newItems := scrapePage(it)
				resultChan <- newItems
			}(item)
		}

		wg.Wait()
		close(resultChan)

		for newItems := range resultChan {
			for _, ni := range newItems {
				if len(queue) < MaxQueue {
					queue = append(queue, ni)
				}
			}
		}

		mu.Lock()
		fmt.Printf("\n📊 Status — Emails: %d | Queue: %d | Visited: %d\n\n",
			len(emailSet), len(queue), len(visitedSet))
		mu.Unlock()
	}

	wg.Wait()
}

// ==============================
// MAIN
// ==============================
func main() {
	rand.Seed(time.Now().UnixNano())

	loadExistingEmails()
	run()
	saveProgress()

	// Print summary
	fmt.Printf("\n%s\n", strings.Repeat("=", 60))
	fmt.Println("   SCRAPING COMPLETE")
	fmt.Printf("%s\n", strings.Repeat("=", 60))

	f, err := os.Open(OutputFile)
	if err != nil {
		fmt.Println("  ⚠ No emails scraped.")
		return
	}
	defer f.Close()

	reader := csv.NewReader(f)
	rows, err := reader.ReadAll()
	if err != nil {
		fmt.Printf("  ⚠ Could not read CSV: %v\n", err)
		return
	}

	fmt.Printf("   TOTAL EMAILS IN CSV : %d\n\n", len(rows)-1)
	for i, row := range rows[1:] {
		if len(row) >= 3 {
			fmt.Printf("  %6d. %-45s | %-30s | %s\n",
				i+1,
				truncate(row[0], 45),
				truncate(row[1], 30),
				truncate(row[2], 30),
			)
		}
	}
	fmt.Printf("\n✅ Saved to %s\n", OutputFile)
}