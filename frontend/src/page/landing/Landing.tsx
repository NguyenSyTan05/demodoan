"use client";

import { useEffect, useSyncExternalStore } from "react";
import { Link } from "@/lib/router-compat";
import { useStoredSession } from "@/lib/session";
import SiteHeader from "@/components/shell/site-header";
import api from "../../services/api";
import authService from "../../services/auth.service";
import {
  ArrowRight,
  Brain,
  Languages,
  LayoutGrid,
  Play,
  Sparkles,
} from "lucide-react";
import styles from "./landing.module.css";

const copy = {
  vi: {
    features: "Tính năng chính",
    solution: "Giải pháp EMI",
    impact: "Hiệu quả",
    badge: "Trợ lý AI chuyên dụng cho lớp học quốc tế DTU",
    headline: "Phá vỡ rào cản ngôn ngữ trong",
    headlineAccent: "Lớp học Song ngữ EMI",
    intro:
      "Tích hợp công nghệ Speech-to-Text, dịch thuật thời gian thực và nhóm câu hỏi thông minh giúp kết nối hoàn hảo giữa giảng viên nước ngoài và sinh viên.",
    enterClass: "Vào phòng học ngay",
    learnMore: "Tìm hiểu thêm",
    featureTitle: "Một lớp học, nhiều cách kết nối",
    featureIntro:
      "Các công cụ thiết yếu được kết hợp trong một không gian học tập trực tuyến.",
    captions: "Phụ đề trực tiếp",
    captionsText: "Theo dõi bài giảng với nhận dạng giọng nói và phụ đề song ngữ theo thời gian thực.",
    questions: "Hỏi đáp thông minh",
    questionsText: "Gửi câu hỏi ẩn danh và giúp giảng viên nắm bắt điều cả lớp đang quan tâm.",
    slides: "Chia sẻ slide",
    slidesText: "Xem nội dung bài giảng đồng bộ ngay trong phòng học.",
    solutionTitle: "Được thiết kế cho lớp học EMI",
    solutionText:
      "ClassBridge kết nối bài giảng tiếng Anh với trải nghiệm học tập dễ tiếp cận hơn cho sinh viên Việt Nam.",
    solutionCta: "Khám phá công cụ học tập",
    impactTitle: "Tập trung vào điều quan trọng: học tập",
    impactText:
      "Giảm trở ngại ngôn ngữ, khuyến khích đặt câu hỏi và tạo thêm cơ hội để mọi sinh viên tham gia.",
    impactCta: "Bắt đầu sử dụng ClassBridge",
    toolsLabel: "Lối tắt đến các tính năng",
  },
  en: {
    features: "Key features",
    solution: "EMI solution",
    impact: "Impact",
    badge: "AI assistant for DTU international classrooms",
    headline: "Break language barriers in",
    headlineAccent: "Bilingual EMI classrooms",
    intro:
      "Speech-to-text, real-time translation, and smart question grouping bring international instructors and students closer together.",
    enterClass: "Enter the classroom",
    learnMore: "Learn more",
    featureTitle: "One classroom, more ways to connect",
    featureIntro:
      "Essential tools come together in one online learning space.",
    captions: "Live captions",
    captionsText: "Follow lectures with real-time speech recognition and bilingual captions.",
    questions: "Smart Q&A",
    questionsText: "Ask questions anonymously and help instructors understand what the class needs.",
    slides: "Shared slides",
    slidesText: "Follow lecture materials together in the classroom.",
    solutionTitle: "Made for EMI classrooms",
    solutionText:
      "ClassBridge connects English-language lectures with a more accessible learning experience for Vietnamese students.",
    solutionCta: "Explore learning tools",
    impactTitle: "Focus on what matters: learning",
    impactText:
      "Reduce language friction, encourage questions, and create more opportunities for every student to participate.",
    impactCta: "Get started with ClassBridge",
    toolsLabel: "Feature shortcuts",
  },
} as const;

function subscribeToLanguage(onStoreChange: () => void) {
  window.addEventListener("storage", onStoreChange);
  window.addEventListener("classbridge-language-change", onStoreChange);
  return () => {
    window.removeEventListener("storage", onStoreChange);
    window.removeEventListener("classbridge-language-change", onStoreChange);
  };
}

function getLanguageSnapshot(): "vi" | "en" {
  return localStorage.getItem("app_lang") === "en" ? "en" : "vi";
}

function getServerLanguageSnapshot(): "vi" {
  return "vi";
}

export default function Landing() {
  const session = useStoredSession();
  const startHref = session ? session.home : "/login";
  const language = useSyncExternalStore(
    subscribeToLanguage,
    getLanguageSnapshot,
    getServerLanguageSnapshot,
  );
  const text = copy[language];

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  const changeLanguage = (nextLanguage: "vi" | "en") => {
    localStorage.setItem("app_lang", nextLanguage);
    window.dispatchEvent(
      new CustomEvent("classbridge-language-change", {
        detail: nextLanguage.toUpperCase(),
      }),
    );
  };

  const handleLogout = async () => {
    try {
      await api.post("/auth/logout");
    } catch {
      /* Ignore logout audit errors. */
    }
    authService.logout();
    window.dispatchEvent(new Event("storage"));
  };

  return (
    <div className={styles.container}>
      <SiteHeader
        language={language}
        onLanguageChange={changeLanguage}
        session={session}
        onLogout={handleLogout}
      />

      <main>
        <section className={styles.main} aria-labelledby="landing-title">
          <div className={styles.badge}>
            <Sparkles size={14} aria-hidden="true" />
            {text.badge}
          </div>
          <h1 id="landing-title" className={styles.title}>
            {text.headline}
            <br />
            {" "}
            <span className={styles.highlightText}>{text.headlineAccent}</span>
          </h1>
          <p className={styles.subtitle}>{text.intro}</p>
          <div className={styles.actionButtons}>
            <Link to={startHref} className={`${styles.primaryBtn} ${styles.actionLink}`}>
              {text.enterClass}
              <ArrowRight size={16} aria-hidden="true" />
            </Link>
            <a href="#tinh-nang" className={styles.secondaryBtn}>
              <span className={styles.playIconWrapper}>
                <Play size={10} fill="currentColor" aria-hidden="true" />
              </span>
              {text.learnMore}
            </a>
          </div>
        </section>

        <section id="tinh-nang" className={styles.contentSection} aria-labelledby="features-title">
          <p className={styles.sectionEyebrow}>{text.features}</p>
          <h2 id="features-title" className={styles.sectionTitle}>{text.featureTitle}</h2>
          <p className={styles.sectionIntro}>{text.featureIntro}</p>
          <div className={styles.featureGrid}>
            <a href="#giai-phap" className={styles.featureCard}>
              <span className={styles.featureIcon}><Languages size={20} aria-hidden="true" /></span>
              <h3>{text.captions}</h3>
              <p>{text.captionsText}</p>
            </a>
            <a href="#hieu-qua" className={styles.featureCard}>
              <span className={styles.featureIcon}><Brain size={20} aria-hidden="true" /></span>
              <h3>{text.questions}</h3>
              <p>{text.questionsText}</p>
            </a>
            <a href={startHref} className={styles.featureCard}>
              <span className={styles.featureIcon}><LayoutGrid size={20} aria-hidden="true" /></span>
              <h3>{text.slides}</h3>
              <p>{text.slidesText}</p>
            </a>
          </div>
        </section>

        <section id="giai-phap" className={`${styles.contentSection} ${styles.alternateSection}`}>
          <p className={styles.sectionEyebrow}>{text.solution}</p>
          <h2 className={styles.sectionTitle}>{text.solutionTitle}</h2>
          <p className={styles.sectionIntro}>{text.solutionText}</p>
          <Link to={startHref} className={styles.textLink}>
            {text.solutionCta}<ArrowRight size={16} aria-hidden="true" />
          </Link>
        </section>

        <section id="hieu-qua" className={styles.contentSection}>
          <p className={styles.sectionEyebrow}>{text.impact}</p>
          <h2 className={styles.sectionTitle}>{text.impactTitle}</h2>
          <p className={styles.sectionIntro}>{text.impactText}</p>
          <Link to={startHref} className={styles.textLink}>
            {text.impactCta}<ArrowRight size={16} aria-hidden="true" />
          </Link>
        </section>
      </main>

      <aside aria-label={text.toolsLabel} className={styles.sidebar}>
        <a href="#tinh-nang" aria-label={text.captions} className={`${styles.sidebarIcon} ${styles.sidebarIconBrain}`}>
          <Brain size={18} aria-hidden="true" />
        </a>
        <a href="#giai-phap" aria-label={text.solution} className={styles.sidebarIcon}>
          <Languages size={18} aria-hidden="true" />
        </a>
        <a href="#hieu-qua" aria-label={text.impact} className={styles.sidebarIcon}>
          <LayoutGrid size={18} aria-hidden="true" />
        </a>
        <Link to={startHref} aria-label={text.enterClass} className={styles.sidebarIconActive}>
          <span>AI</span>
        </Link>
      </aside>

    </div>
  );
}
