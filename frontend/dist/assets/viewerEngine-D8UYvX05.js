import{E as e,T as t,b as n,v as r,x as i,y as a}from"./ViewportOverlays-C7aWr_C2.js";import{$ as o,G as s,J as c,K as l,Q as u,X as d,Y as f,Z as p,et as m,nt as h,q as g,rt as _}from"./index-CyV_JUtp.js";import{$ as v,A as ee,B as te,C as ne,D as y,E as b,F as re,H as ie,I as ae,K as oe,L as se,M as x,N as ce,O as le,P as ue,Q as S,R as de,S as fe,T as C,U as pe,X as w,Y as me,Z as T,_ as he,a as ge,at as E,b as _e,c as D,ct as ve,d as ye,et as be,h as xe,i as Se,it as Ce,j as we,k as O,l as k,m as Te,n as Ee,nt as De,o as A,ot as j,q as Oe,r as ke,rt as Ae,st as je,t as Me,u as Ne,v as M,w as Pe,x as Fe,z as Ie}from"./OrbitControls-C2KlVucn.js";import{r as Le}from"./cameraSync-CjWboI4O.js";var Re=new A,N=new E,ze=class extends fe{constructor(){super(),this.isLineSegmentsGeometry=!0,this.type=`LineSegmentsGeometry`,this.setIndex([0,2,1,2,3,1,2,4,3,4,5,3,4,6,5,6,7,5]),this.setAttribute(`position`,new he([-1,2,0,1,2,0,-1,1,0,1,1,0,-1,0,0,1,0,0,-1,-1,0,1,-1,0],3)),this.setAttribute(`uv`,new he([-1,2,1,2,-1,1,1,1,-1,-1,1,-1,-1,-2,1,-2],2))}applyMatrix4(e){let t=this.attributes.instanceStart,n=this.attributes.instanceEnd;return t!==void 0&&(t.applyMatrix4(e),n.applyMatrix4(e),t.needsUpdate=!0),this.boundingBox!==null&&this.computeBoundingBox(),this.boundingSphere!==null&&this.computeBoundingSphere(),this}setPositions(e){let t;e instanceof Float32Array?t=e:Array.isArray(e)&&(t=new Float32Array(e));let n=new ne(t,6,1);return this.setAttribute(`instanceStart`,new C(n,3,0)),this.setAttribute(`instanceEnd`,new C(n,3,3)),this.instanceCount=this.attributes.instanceStart.count,this.computeBoundingBox(),this.computeBoundingSphere(),this}setColors(e){let t;e instanceof Float32Array?t=e:Array.isArray(e)&&(t=new Float32Array(e));let n=new ne(t,6,1);return this.setAttribute(`instanceColorStart`,new C(n,3,0)),this.setAttribute(`instanceColorEnd`,new C(n,3,3)),this}fromWireframeGeometry(e){return this.setPositions(e.attributes.position.array),this}fromEdgesGeometry(e){return this.setPositions(e.attributes.position.array),this}fromMesh(e){return this.fromWireframeGeometry(new ve(e.geometry)),this}fromLineSegments(e){let t=e.geometry;return this.setPositions(t.attributes.position.array),this}computeBoundingBox(){this.boundingBox===null&&(this.boundingBox=new A);let e=this.attributes.instanceStart,t=this.attributes.instanceEnd;e!==void 0&&t!==void 0&&(this.boundingBox.setFromBufferAttribute(e),Re.setFromBufferAttribute(t),this.boundingBox.union(Re))}computeBoundingSphere(){this.boundingSphere===null&&(this.boundingSphere=new S),this.boundingBox===null&&this.computeBoundingBox();let e=this.attributes.instanceStart,t=this.attributes.instanceEnd;if(e!==void 0&&t!==void 0){let n=this.boundingSphere.center;this.boundingBox.getCenter(n);let r=0;for(let i=0,a=e.count;i<a;i++)N.fromBufferAttribute(e,i),r=Math.max(r,n.distanceToSquared(N)),N.fromBufferAttribute(t,i),r=Math.max(r,n.distanceToSquared(N));this.boundingSphere.radius=Math.sqrt(r),isNaN(this.boundingSphere.radius)&&console.error(`THREE.LineSegmentsGeometry.computeBoundingSphere(): Computed radius is NaN. The instanced position data is likely to have NaN values.`,this)}}toJSON(){}};ke.line={worldUnits:{value:1},linewidth:{value:1},resolution:{value:new Ce(1,1)},dashOffset:{value:0},dashScale:{value:1},dashSize:{value:1},gapSize:{value:1}},Ee.line={uniforms:De.merge([ke.common,ke.fog,ke.line]),vertexShader:`
		#include <common>
		#include <color_pars_vertex>
		#include <fog_pars_vertex>
		#include <logdepthbuf_pars_vertex>
		#include <clipping_planes_pars_vertex>

		uniform float linewidth;
		uniform vec2 resolution;

		attribute vec3 instanceStart;
		attribute vec3 instanceEnd;

		attribute vec3 instanceColorStart;
		attribute vec3 instanceColorEnd;

		#ifdef WORLD_UNITS

			varying vec4 worldPos;
			varying vec3 worldStart;
			varying vec3 worldEnd;

			#ifdef USE_DASH

				varying vec2 vUv;

			#endif

		#else

			varying vec2 vUv;

		#endif

		#ifdef USE_DASH

			uniform float dashScale;
			attribute float instanceDistanceStart;
			attribute float instanceDistanceEnd;
			varying float vLineDistance;

		#endif

		void trimSegment( const in vec4 start, inout vec4 end ) {

			// trim end segment so it terminates between the camera plane and the near plane

			// conservative estimate of the near plane
			float a = projectionMatrix[ 2 ][ 2 ]; // 3nd entry in 3th column
			float b = projectionMatrix[ 3 ][ 2 ]; // 3nd entry in 4th column
			float nearEstimate = - 0.5 * b / a;

			float alpha = ( nearEstimate - start.z ) / ( end.z - start.z );

			end.xyz = mix( start.xyz, end.xyz, alpha );

		}

		void main() {

			#ifdef USE_COLOR

				vColor.xyz = ( position.y < 0.5 ) ? instanceColorStart : instanceColorEnd;

			#endif

			#ifdef USE_DASH

				vLineDistance = ( position.y < 0.5 ) ? dashScale * instanceDistanceStart : dashScale * instanceDistanceEnd;
				vUv = uv;

			#endif

			float aspect = resolution.x / resolution.y;

			// camera space
			vec4 start = modelViewMatrix * vec4( instanceStart, 1.0 );
			vec4 end = modelViewMatrix * vec4( instanceEnd, 1.0 );

			#ifdef WORLD_UNITS

				worldStart = start.xyz;
				worldEnd = end.xyz;

			#else

				vUv = uv;

			#endif

			// special case for perspective projection, and segments that terminate either in, or behind, the camera plane
			// clearly the gpu firmware has a way of addressing this issue when projecting into ndc space
			// but we need to perform ndc-space calculations in the shader, so we must address this issue directly
			// perhaps there is a more elegant solution -- WestLangley

			bool perspective = ( projectionMatrix[ 2 ][ 3 ] == - 1.0 ); // 4th entry in the 3rd column

			if ( perspective ) {

				if ( start.z < 0.0 && end.z >= 0.0 ) {

					trimSegment( start, end );

				} else if ( end.z < 0.0 && start.z >= 0.0 ) {

					trimSegment( end, start );

				}

			}

			// clip space
			vec4 clipStart = projectionMatrix * start;
			vec4 clipEnd = projectionMatrix * end;

			// ndc space
			vec3 ndcStart = clipStart.xyz / clipStart.w;
			vec3 ndcEnd = clipEnd.xyz / clipEnd.w;

			// direction
			vec2 dir = ndcEnd.xy - ndcStart.xy;

			// account for clip-space aspect ratio
			dir.x *= aspect;
			dir = normalize( dir );

			#ifdef WORLD_UNITS

				vec3 worldDir = normalize( end.xyz - start.xyz );
				vec3 tmpFwd = normalize( mix( start.xyz, end.xyz, 0.5 ) );
				vec3 worldUp = normalize( cross( worldDir, tmpFwd ) );
				vec3 worldFwd = cross( worldDir, worldUp );
				worldPos = position.y < 0.5 ? start: end;

				// height offset
				float hw = linewidth * 0.5;
				worldPos.xyz += position.x < 0.0 ? hw * worldUp : - hw * worldUp;

				// don't extend the line if we're rendering dashes because we
				// won't be rendering the endcaps
				#ifndef USE_DASH

					// cap extension
					worldPos.xyz += position.y < 0.5 ? - hw * worldDir : hw * worldDir;

					// add width to the box
					worldPos.xyz += worldFwd * hw;

					// endcaps
					if ( position.y > 1.0 || position.y < 0.0 ) {

						worldPos.xyz -= worldFwd * 2.0 * hw;

					}

				#endif

				// project the worldpos
				vec4 clip = projectionMatrix * worldPos;

				// shift the depth of the projected points so the line
				// segments overlap neatly
				vec3 clipPose = ( position.y < 0.5 ) ? ndcStart : ndcEnd;
				clip.z = clipPose.z * clip.w;

			#else

				vec2 offset = vec2( dir.y, - dir.x );
				// undo aspect ratio adjustment
				dir.x /= aspect;
				offset.x /= aspect;

				// sign flip
				if ( position.x < 0.0 ) offset *= - 1.0;

				// endcaps
				if ( position.y < 0.0 ) {

					offset += - dir;

				} else if ( position.y > 1.0 ) {

					offset += dir;

				}

				// adjust for linewidth
				offset *= linewidth;

				// adjust for clip-space to screen-space conversion // maybe resolution should be based on viewport ...
				offset /= resolution.y;

				// select end
				vec4 clip = ( position.y < 0.5 ) ? clipStart : clipEnd;

				// back to clip space
				offset *= clip.w;

				clip.xy += offset;

			#endif

			gl_Position = clip;

			vec4 mvPosition = ( position.y < 0.5 ) ? start : end; // this is an approximation

			#include <logdepthbuf_vertex>
			#include <clipping_planes_vertex>
			#include <fog_vertex>

		}
		`,fragmentShader:`
		uniform vec3 diffuse;
		uniform float opacity;
		uniform float linewidth;

		#ifdef USE_DASH

			uniform float dashOffset;
			uniform float dashSize;
			uniform float gapSize;

		#endif

		varying float vLineDistance;

		#ifdef WORLD_UNITS

			varying vec4 worldPos;
			varying vec3 worldStart;
			varying vec3 worldEnd;

			#ifdef USE_DASH

				varying vec2 vUv;

			#endif

		#else

			varying vec2 vUv;

		#endif

		#include <common>
		#include <color_pars_fragment>
		#include <fog_pars_fragment>
		#include <logdepthbuf_pars_fragment>
		#include <clipping_planes_pars_fragment>

		vec2 closestLineToLine(vec3 p1, vec3 p2, vec3 p3, vec3 p4) {

			float mua;
			float mub;

			vec3 p13 = p1 - p3;
			vec3 p43 = p4 - p3;

			vec3 p21 = p2 - p1;

			float d1343 = dot( p13, p43 );
			float d4321 = dot( p43, p21 );
			float d1321 = dot( p13, p21 );
			float d4343 = dot( p43, p43 );
			float d2121 = dot( p21, p21 );

			float denom = d2121 * d4343 - d4321 * d4321;

			float numer = d1343 * d4321 - d1321 * d4343;

			mua = numer / denom;
			mua = clamp( mua, 0.0, 1.0 );
			mub = ( d1343 + d4321 * ( mua ) ) / d4343;
			mub = clamp( mub, 0.0, 1.0 );

			return vec2( mua, mub );

		}

		void main() {

			float alpha = opacity;
			vec4 diffuseColor = vec4( diffuse, alpha );

			#include <clipping_planes_fragment>

			#ifdef USE_DASH

				if ( vUv.y < - 1.0 || vUv.y > 1.0 ) discard; // discard endcaps

				if ( mod( vLineDistance + dashOffset, dashSize + gapSize ) > dashSize ) discard; // todo - FIX

			#endif

			#ifdef WORLD_UNITS

				// Find the closest points on the view ray and the line segment
				vec3 rayEnd = normalize( worldPos.xyz ) * 1e5;
				vec3 lineDir = worldEnd - worldStart;
				vec2 params = closestLineToLine( worldStart, worldEnd, vec3( 0.0, 0.0, 0.0 ), rayEnd );

				vec3 p1 = worldStart + lineDir * params.x;
				vec3 p2 = rayEnd * params.y;
				vec3 delta = p1 - p2;
				float len = length( delta );
				float norm = len / linewidth;

				#ifndef USE_DASH

					#ifdef USE_ALPHA_TO_COVERAGE

						float dnorm = fwidth( norm );
						alpha = 1.0 - smoothstep( 0.5 - dnorm, 0.5 + dnorm, norm );

					#else

						if ( norm > 0.5 ) {

							discard;

						}

					#endif

				#endif

			#else

				#ifdef USE_ALPHA_TO_COVERAGE

					// artifacts appear on some hardware if a derivative is taken within a conditional
					float a = vUv.x;
					float b = ( vUv.y > 0.0 ) ? vUv.y - 1.0 : vUv.y + 1.0;
					float len2 = a * a + b * b;
					float dlen = fwidth( len2 );

					if ( abs( vUv.y ) > 1.0 ) {

						alpha = 1.0 - smoothstep( 1.0 - dlen, 1.0 + dlen, len2 );

					}

				#else

					if ( abs( vUv.y ) > 1.0 ) {

						float a = vUv.x;
						float b = ( vUv.y > 0.0 ) ? vUv.y - 1.0 : vUv.y + 1.0;
						float len2 = a * a + b * b;

						if ( len2 > 1.0 ) discard;

					}

				#endif

			#endif

			#include <logdepthbuf_fragment>
			#include <color_fragment>

			gl_FragColor = vec4( diffuseColor.rgb, alpha );

			#include <tonemapping_fragment>
			#include <colorspace_fragment>
			#include <fog_fragment>
			#include <premultiplied_alpha_fragment>

		}
		`};var Be=class extends w{constructor(e){super({type:`LineMaterial`,uniforms:De.clone(Ee.line.uniforms),vertexShader:Ee.line.vertexShader,fragmentShader:Ee.line.fragmentShader,clipping:!0}),this.isLineMaterial=!0,this.setValues(e)}get color(){return this.uniforms.diffuse.value}set color(e){this.uniforms.diffuse.value=e}get worldUnits(){return`WORLD_UNITS`in this.defines}set worldUnits(e){e===!0!==this.worldUnits&&(this.needsUpdate=!0),e===!0?this.defines.WORLD_UNITS=``:delete this.defines.WORLD_UNITS}get linewidth(){return this.uniforms.linewidth.value}set linewidth(e){this.uniforms.linewidth&&(this.uniforms.linewidth.value=e)}get dashed(){return`USE_DASH`in this.defines}set dashed(e){e===!0!==this.dashed&&(this.needsUpdate=!0),e===!0?this.defines.USE_DASH=``:delete this.defines.USE_DASH}get dashScale(){return this.uniforms.dashScale.value}set dashScale(e){this.uniforms.dashScale.value=e}get dashSize(){return this.uniforms.dashSize.value}set dashSize(e){this.uniforms.dashSize.value=e}get dashOffset(){return this.uniforms.dashOffset.value}set dashOffset(e){this.uniforms.dashOffset.value=e}get gapSize(){return this.uniforms.gapSize.value}set gapSize(e){this.uniforms.gapSize.value=e}get opacity(){return this.uniforms.opacity.value}set opacity(e){this.uniforms&&(this.uniforms.opacity.value=e)}get resolution(){return this.uniforms.resolution.value}set resolution(e){this.uniforms.resolution.value.copy(e)}get alphaToCoverage(){return`USE_ALPHA_TO_COVERAGE`in this.defines}set alphaToCoverage(e){this.defines&&(e===!0!==this.alphaToCoverage&&(this.needsUpdate=!0),e===!0?this.defines.USE_ALPHA_TO_COVERAGE=``:delete this.defines.USE_ALPHA_TO_COVERAGE)}},P=new j,Ve=new E,He=new E,F=new j,I=new j,L=new j,Ue=new E,We=new ce,R=new b,Ge=new E,z=new A,Ke=new S,B=new j,V,H;function qe(e,t,n){return B.set(0,0,-t,1).applyMatrix4(e.projectionMatrix),B.multiplyScalar(1/B.w),B.x=H/n.width,B.y=H/n.height,B.applyMatrix4(e.projectionMatrixInverse),B.multiplyScalar(1/B.w),Math.abs(Math.max(B.x,B.y))}function U(e,t){let n=e.matrixWorld,r=e.geometry,i=r.attributes.instanceStart,a=r.attributes.instanceEnd,o=Math.min(r.instanceCount,i.count);for(let r=0,s=o;r<s;r++){R.start.fromBufferAttribute(i,r),R.end.fromBufferAttribute(a,r),R.applyMatrix4(n);let o=new E,s=new E;V.distanceSqToSegment(R.start,R.end,s,o),s.distanceTo(o)<H*.5&&t.push({point:s,pointOnLine:o,distance:V.origin.distanceTo(s),object:e,face:null,faceIndex:r,uv:null,uv1:null})}}function Je(e,t,n){let r=t.projectionMatrix,i=e.material.resolution,a=e.matrixWorld,o=e.geometry,s=o.attributes.instanceStart,c=o.attributes.instanceEnd,l=Math.min(o.instanceCount,s.count),u=-t.near;V.at(1,L),L.w=1,L.applyMatrix4(t.matrixWorldInverse),L.applyMatrix4(r),L.multiplyScalar(1/L.w),L.x*=i.x/2,L.y*=i.y/2,L.z=0,Ue.copy(L),We.multiplyMatrices(t.matrixWorldInverse,a);for(let t=0,o=l;t<o;t++){if(F.fromBufferAttribute(s,t),I.fromBufferAttribute(c,t),F.w=1,I.w=1,F.applyMatrix4(We),I.applyMatrix4(We),F.z>u&&I.z>u)continue;if(F.z>u){let e=F.z-I.z,t=(F.z-u)/e;F.lerp(I,t)}else if(I.z>u){let e=I.z-F.z,t=(I.z-u)/e;I.lerp(F,t)}F.applyMatrix4(r),I.applyMatrix4(r),F.multiplyScalar(1/F.w),I.multiplyScalar(1/I.w),F.x*=i.x/2,F.y*=i.y/2,I.x*=i.x/2,I.y*=i.y/2,R.start.copy(F),R.start.z=0,R.end.copy(I),R.end.z=0;let o=R.closestPointToPointParameter(Ue,!0);R.at(o,Ge);let l=x.lerp(F.z,I.z,o),d=l>=-1&&l<=1,f=Ue.distanceTo(Ge)<H*.5;if(d&&f){R.start.fromBufferAttribute(s,t),R.end.fromBufferAttribute(c,t),R.start.applyMatrix4(a),R.end.applyMatrix4(a);let r=new E,i=new E;V.distanceSqToSegment(R.start,R.end,i,r),n.push({point:i,pointOnLine:r,distance:V.origin.distanceTo(i),object:e,face:null,faceIndex:t,uv:null,uv1:null})}}}var Ye=class extends ue{constructor(e=new ze,t=new Be({color:Math.random()*16777215})){super(e,t),this.isLineSegments2=!0,this.type=`LineSegments2`}computeLineDistances(){let e=this.geometry,t=e.attributes.instanceStart,n=e.attributes.instanceEnd,r=new Float32Array(2*t.count);for(let e=0,i=0,a=t.count;e<a;e++,i+=2)Ve.fromBufferAttribute(t,e),He.fromBufferAttribute(n,e),r[i]=i===0?0:r[i-1],r[i+1]=r[i]+Ve.distanceTo(He);let i=new ne(r,2,1);return e.setAttribute(`instanceDistanceStart`,new C(i,1,0)),e.setAttribute(`instanceDistanceEnd`,new C(i,1,1)),this}raycast(e,t){let n=this.material.worldUnits,r=e.camera;r===null&&!n&&console.error(`LineSegments2: "Raycaster.camera" needs to be set in order to raycast against LineSegments2 while worldUnits is set to false.`);let i=e.params.Line2===void 0?0:e.params.Line2.threshold||0;V=e.ray;let a=this.matrixWorld,o=this.geometry,s=this.material;H=s.linewidth+i,o.boundingSphere===null&&o.computeBoundingSphere(),Ke.copy(o.boundingSphere).applyMatrix4(a);let c;if(c=n?H*.5:qe(r,Math.max(r.near,Ke.distanceToPoint(V.origin)),s.resolution),Ke.radius+=c,V.intersectsSphere(Ke)===!1)return;o.boundingBox===null&&o.computeBoundingBox(),z.copy(o.boundingBox).applyMatrix4(a);let l;l=n?H*.5:qe(r,Math.max(r.near,z.distanceToPoint(V.origin)),s.resolution),z.expandByScalar(l),V.intersectsBox(z)!==!1&&(n?U(this,t):Je(this,r,t))}onBeforeRender(e){let t=this.material.uniforms;t&&t.resolution&&(e.getViewport(P),this.material.uniforms.resolution.value.set(P.z,P.w))}},Xe=[0,0,1],Ze=[1,0,0],Qe=.001,$e={length:0,fallback:!1};function W(e,t,n,r,i,a,o,s,c,l,u){let d=a-n,f=o-r,p=s-i,m=Math.hypot(d,f,p);if($e.fallback=!1,!(m>0))return e.fill(0,t,t+16),$e.length=0,$e;d/=m,f/=m,p/=m;let h=Math.hypot(c,l,u),g=f*u-p*l,_=p*c-d*u,v=d*l-f*c,ee=Math.hypot(g,_,v);if(!(h>0)||ee<Qe*h){$e.fallback=!0;let e=Math.abs(p)<.95?Xe:Ze;g=f*e[2]-p*e[1],_=p*e[0]-d*e[2],v=d*e[1]-f*e[0],ee=Math.hypot(g,_,v)}g/=ee,_/=ee,v/=ee;let te=_*p-v*f,ne=v*d-g*p,y=g*f-_*d;return e[t]=d*m,e[t+1]=f*m,e[t+2]=p*m,e[t+3]=0,e[t+4]=te,e[t+5]=ne,e[t+6]=y,e[t+7]=0,e[t+8]=g,e[t+9]=_,e[t+10]=v,e[t+11]=0,e[t+12]=n,e[t+13]=r,e[t+14]=i,e[t+15]=1,$e.length=m,$e}function et({positions:e,beams:t,orient:n=null,offsets:r=null},i,a,o=0,s=i.length){let c=0;for(let l=o;l<s;l+=1){let o=i[l],s=t[o*4+2]*3,u=t[o*4+3]*3,d=e[s],f=e[s+1],p=e[s+2],m=e[u],h=e[u+1],g=e[u+2];if(r){let e=o*6;d+=r[e],f+=r[e+1],p+=r[e+2],m+=r[e+3],h+=r[e+4],g+=r[e+5]}let _=o*3;(n?W(a,l*16,d,f,p,m,h,g,n[_],n[_+1],n[_+2]):W(a,l*16,d,f,p,m,h,g,0,0,0)).fallback&&(c+=1)}return c}var tt=1710638,nt=855322,rt={conm2:8,spc:7},it=6,at=10,G={core:u.core,outline:u.outline,elemPx:6,elemOutlinePx:10,nodePx:14,nodeOutlinePx:18},ot={metalness:.15,roughness:.55,flatShading:!0},K=5,st=new E(0,0,1),ct=35,lt=92,ut=10,dt=2e4,ft=2e5,pt=723734,mt=[];function q(e){e.traverse(e=>{e.geometry?.dispose?.(),(Array.isArray(e.material)?e.material:e.material?[e.material]:[]).forEach(e=>{e.userData?.sharedMap||e.map?.dispose?.(),e.dispose()})})}function ht(){this.array=null}var gt=()=>Math.min(window.devicePixelRatio||1,2),_t=null;function vt(){if(_t)return _t;let e=document.createElement(`canvas`);e.width=32,e.height=32;let t=e.getContext(`2d`);return t&&(t.fillStyle=`#ffffff`,t.beginPath(),t.arc(16,16,15,0,Math.PI*2),t.fill()),_t=new Ne(e),_t}var J=null;function yt(){if(J)return J;let e=document.createElement(`canvas`);e.width=32,e.height=32;let t=e.getContext(`2d`);return t&&(t.strokeStyle=`#ffffff`,t.lineWidth=6,t.beginPath(),t.arc(16,16,12,0,Math.PI*2),t.stroke()),J=new Ne(e),J}var bt=()=>new Promise(e=>{setTimeout(e,0)}),xt=`
attribute float lbGroup;
varying float vLbGroup;
uniform sampler2D uGroupVis;
uniform float uGroupVisW;
uniform float uNoGroup;
`,St=`
vLbGroup = lbGroup;
{
  float lbG = lbGroup < -0.5 ? uNoGroup : lbGroup;
  ivec2 lbC = ivec2(int(mod(lbG, uGroupVisW)), int(floor(lbG / uGroupVisW)));
  if (texelFetch(uGroupVis, lbC, 0).r < 0.5) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}
`,Y=`
varying float vLbGroup;
uniform float uColorByGroup;
uniform vec3 uGroupPalette[${c.length}];
uniform vec3 uNoGroupColor;
`,Ct=`
if (uColorByGroup > 0.5) {
  diffuseColor.rgb = vLbGroup < -0.5 ? uNoGroupColor
    : uGroupPalette[int(mod(floor(vLbGroup + 0.5), ${c.length}.0))];
}
`,X=`
attribute float lbClass;
varying float vLbClass;
uniform vec3 uClassMask;
uniform float uDepthBias;
`,Z=`
vLbClass = lbClass;
{
  int lbK = int(lbClass + 0.5);
  float lbOn = lbK == 0 ? uClassMask.x : lbK == 1 ? uClassMask.y : uClassMask.z;
  if (lbOn < 0.5) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
  // 깊이만 카메라 쪽으로 당긴다 — 절점이 1D 단면·쉘 면에 파묻히지 않게(화면 위치는 그대로).
  gl_Position.z -= uDepthBias * gl_Position.w;
}
`,wt=`
varying float vLbClass;
uniform vec3 uClassColors[3];
`,Tt=`
{
  vec2 lbP = gl_PointCoord * 2.0 - 1.0;
  float lbR = dot(lbP, lbP);
  if (lbR > 1.0) discard;
  int lbK = int(vLbClass + 0.5);
  vec3 lbCol = lbK == 0 ? uClassColors[0] : lbK == 1 ? uClassColors[1] : uClassColors[2];
  // 바깥 고리를 어둡게 — 밝은 쉘 위에서도 점의 모양이 보이게
  diffuseColor.rgb = lbR > 0.45 ? lbCol * 0.42 : lbCol;
}
`;function Q(e,t,{colorable:n=!1,node:r=!1}={}){return e.onBeforeCompile=e=>{Object.assign(e.uniforms,t);let i=e.vertexShader.replace(`#include <common>`,`#include <common>\n${xt}${r?X:``}`).replace(`#include <project_vertex>`,`#include <project_vertex>\n${St}${r?Z:``}`),a=e.fragmentShader;(n||r)&&(a=a.replace(`#include <common>`,`#include <common>\n${Y}${r?wt:``}`).replace(`#include <color_fragment>`,`#include <color_fragment>\n${r?Tt:Ct}`)),e.vertexShader=i,e.fragmentShader=a},e.customProgramCacheKey=()=>`lb:${n?`c`:``}${r?`n`:``}`,e}function Et(){let e=null,t=null,n=null;return r=>{if(e!==r){let i=new k;i.setAttribute(`position`,r),i.computeBoundingBox(),i.computeBoundingSphere(),e=r,t=i.boundingBox,n=i.boundingSphere}return{box:t,sphere:n}}}function Dt(e,t,n,r){let i=new k;i.setAttribute(`position`,e),i.setAttribute(`lbGroup`,t),i.setIndex(new D(n,1));let{box:a,sphere:o}=r(e);return i.boundingBox=a,i.boundingSphere=o,i}function Ot(e){let t=[e.outer,...e.hole?[e.hole]:[]],n=t.reduce((e,t)=>e+t.length,0),r=new Float32Array(n*2*3),i=0,a=[];for(let e of t){a.push(i);for(let[t,a]of e)r[i*3]=0,r[i*3+1]=t,r[i*3+2]=a,r[(i+n)*3]=1,r[(i+n)*3+1]=t,r[(i+n)*3+2]=a,i+=1}let o=[];t.forEach((e,t)=>{let r=a[t];for(let t=0;t<e.length;t+=1){let i=r+t,a=r+(t+1)%e.length;o.push(i,a,a+n,i,a+n,i+n)}});let s=e.outer.map(([e,t])=>new Ce(e,t)),c=e.hole?[e.hole.map(([e,t])=>new Ce(e,t))]:[];for(let[e,t,r]of T.triangulateShape(s,c))o.push(e,r,t,e+n,t+n,r+n);let l=new k;return l.setAttribute(`position`,new D(r,3)),l.setIndex(o),l}function kt(){let e=new me,t=[[`x`,[1,0,0]],[`y`,[0,1,0]],[`z`,[0,0,1]]],n=[],r=[];for(let[e,i]of t){let t=new ye(l[e]);n.push(0,0,0,...i),r.push(t.r,t.g,t.b,t.r,t.g,t.b)}let i=new k;i.setAttribute(`position`,new he(n,3)),i.setAttribute(`color`,new he(r,3)),e.add(new O(i,new y({vertexColors:!0,depthTest:!1})));for(let[n,r]of t){let t=document.createElement(`canvas`);t.width=64,t.height=64;let i=t.getContext(`2d`);i&&(i.font=`600 46px "Pretendard Variable", "Segoe UI", sans-serif`,i.textAlign=`center`,i.textBaseline=`middle`,i.fillStyle=l[n],i.fillText(n.toUpperCase(),32,34));let a=new Ne(t);a.colorSpace=Oe;let o=new v(new be({map:a,depthTest:!1}));o.position.set(r[0]*1.3,r[1]*1.3,r[2]*1.3),o.scale.setScalar(.62),e.add(o)}return{scene:e,camera:new de(-1.6,1.6,1.6,-1.6,-10,10)}}function At(l){let u=Et(),v=l.clientWidth||800,ne=l.clientHeight||500,b=new Se({antialias:!0});b.setPixelRatio(gt()),b.setSize(v,ne,!1),b.outputColorSpace=Oe,b.toneMapping=0;let x=b.domElement;x.style.width=`100%`,x.style.height=`100%`,x.style.display=`block`,l.appendChild(x);let S=new me;S.background=new ye(tt);let fe=v/ne,C=new de(-fe,fe,1,-1,-100,100),w=new Ie(ct,fe,.1,1e3);C.up.copy(st),w.up.copy(st);let T=C;S.add(new _e(14215935,4013384,1.25)),S.add(new ge(16777215,.28));let ve=new xe(16777215,.55);ve.position.set(4,-5,7);let be=new xe(10471679,.35);be.position.set(-5,4,5),S.add(ve,be);let Ce=new M,Ee=new xe(16777215,1);Ee.position.set(.5,1,.5),Ce.add(Ee),T.add(Ce),S.add(C,w);let De=kt(),A=mt,j=new te(new E(1,0,0),0),ke=0;function Ne(){b.clippingPlanes=mt,b.autoClear=!1,b.setScissorTest(!0),b.setScissor(ut,ut,lt,lt),b.setViewport(ut,ut,lt,lt),b.setClearColor(nt,1),b.clear(),b.setScissorTest(!1),b.setClearColor(tt,1),De.camera.quaternion.copy(T.quaternion),De.camera.updateMatrixWorld(),b.render(De.scene,De.camera);let{w:e,h:t}=wt();b.setViewport(0,0,e,t),b.autoClear=!0,b.clippingPlanes=A}let Re=()=>{ke=0,b.clippingPlanes=A,b.render(S,T),I&&Ne()},N=()=>{ke||=requestAnimationFrame(Re)},P=new Me(T,x);P.enableDamping=!1,P.zoomToCursor=!0,P.screenSpacePanning=!0,P.mouseButtons={LEFT:we.ROTATE,MIDDLE:we.DOLLY,RIGHT:we.PAN},P.addEventListener(`change`,N);let Ve=new Set,He=0,F=()=>{if(!He)for(let e of Ve)e()};P.addEventListener(`change`,F);let I=null,L=null,Ue=null,We=null,R=null,Ge=null,z=null,Ke=new Map,B=new Set,V=!0,H=`pid`,qe=`line`,U=null,Je={},Xe={rbe2:!0,rbe3:!0,conm2:!0,spc:!0},Ze=null,Qe=null,$e={visible:!1,classes:[!0,!0,!0]},W=null,_t=0,J=null,xt=null,St=null,Y=null,Ct=null,X=null,Z=null;function wt(){return{w:l.clientWidth||1,h:l.clientHeight||1}}function Tt(){X&&=(q(X.scene),X.target.dispose(),null)}let At=null,jt=typeof window.requestIdleCallback==`function`;function Mt(){At!=null&&(jt?window.cancelIdleCallback(At):clearTimeout(At),At=null)}let Nt=e=>{e.preventDefault(),cancelAnimationFrame(ke),ke=0,Mt()},Pt=()=>{ke=0,Tt(),I&&en(),N()};x.addEventListener(`webglcontextlost`,Nt),x.addEventListener(`webglcontextrestored`,Pt);function Ft(e){return Dt(Ue,We,e,u)}function It(){xt&&=(S.remove(xt),q(xt),null)}function Lt(){Y&&=(S.remove(Y.obj),q(Y.obj),null)}function Rt(){St&&=(S.remove(St),q(St),null)}function zt(){Qe&&=(S.remove(Qe),q(Qe),null)}function Bt(){if(_t+=1,W){S.remove(W.root),q(W.root);for(let e of W.pick.values())e.removeFromParent(),q(e);W=null}}function Vt(){Mt(),It(),Lt(),zt(),Rt(),wn(),Bt(),Tt(),z&&=(S.remove(z),q(z),null),U&&=(S.remove(U),q(U),null),Ze&&=(S.remove(Ze),q(Ze),null),Ge?.dispose(),Ge=null,Ke.clear(),B.clear();for(let e of Object.keys(Je))delete Je[e];I=null,L=null,Ue=null,We=null,R=null,J=null,qe=`line`}function Ht(e,t,n=[0,0,0],r=I?.radius){if(!I)return;let{w:o,h:s}=wt(),c=o/s,l=new E(...e).normalize(),u=new E(...n),d=I.radius;if(T===C){let e=a({dir:l.toArray(),up:t},r,c);C.left=-e.halfWidth,C.right=e.halfWidth,C.top=e.halfHeight,C.bottom=-e.halfHeight,C.near=-(d*20+r*4),C.far=r*4+d*20,C.zoom=1,C.position.copy(u).addScaledVector(l,r*4)}else{let e=i(r,ct,c);w.aspect=c,w.near=Math.max(e*.001,d*1e-5),w.far=e+d*8,w.position.copy(u).addScaledVector(l,e)}if(Math.abs(l.dot(st))>.999){let e=new E(...t).normalize().multiplyScalar(-r*.004);T.position.add(e)}T.up.copy(st),P.target.copy(u),T.updateProjectionMatrix(),P.update(),N()}function Ut(e,t){let n=T.position.clone().sub(P.target);n.lengthSq()===0&&n.set(...r.iso.dir);let i=new E(0,1,0).applyQuaternion(T.quaternion);Ht(n.normalize().toArray(),i.toArray(),e,t)}function Wt(e){if(e===T||!I)return;let t=P.target.clone(),n=T.position.clone().sub(t),r=n.length()||I.radius*4;n.normalize();let{w:i,h:a}=wt(),o=i/a,s=Math.tan(ct*Math.PI/360);if(e===w){let e=(C.top-C.bottom)/(2*C.zoom)/s;w.aspect=o,w.near=Math.max(e*.001,I.radius*1e-5),w.far=e+I.radius*8,w.position.copy(t).addScaledVector(n,e)}else{let e=r*s;C.top=e,C.bottom=-e,C.left=-e*o,C.right=e*o,C.zoom=1,C.near=-I.radius*24,C.far=I.radius*24,C.position.copy(t).addScaledVector(n,I.radius*4)}e.quaternion.copy(T.quaternion),e.up.copy(st),e.add(Ce),T=e,T.updateProjectionMatrix(),P.object=T,P.target.copy(t),P.update(),N()}function Gt(){return qe===`section`&&!!W?.ready}function Kt(e,t,n){return Z?g.unchanged:H===`type`?m(t):H===`section`?_(n):h(e)}function qt(){if(!R)return;R.uColorByGroup.value=+(H===`group`&&!Z);let e=L?.plan;for(let[t,n]of Ke){let r=e?.ranges.get(t)||[];n.beamMats.forEach((e,i)=>e.color.set(Kt(t,n.beamCards[i],r[i]?.type||`LINE`))),n.shellMats.forEach((e,r)=>e.color.set(Kt(t,n.shellCards[r],o.has(n.shellCards[r])?`SOLID`:`SHELL`))),n.edgeMat&&(H===`pid`&&!Z?n.edgeMat.color.set(h(t)).multiplyScalar(.4):n.edgeMat.color.setHex(pt))}for(let e of W?.meshes||[])e.mat.color.set(Kt(e.bucket.pid,e.bucket.card,e.bucket.section.type));N()}function $(){let e=Gt(),t=!!Y;z&&(z.visible=!t);for(let[n,r]of Ke){let i=!B.has(n);if(r.root.visible=i,r.edges&&(r.edges.visible=V),r.beams){let t=L?.plan?.ranges.get(n)||[];r.beams.geometry.groups.forEach((n,i)=>{n.materialIndex=e&&t[i]?.sectioned?r.beamMats.length:i})}let a=X?.groups.get(n);if(a){a.visible=i&&!t;let r=a.userData.lines;if(r){let t=L?.plan?.ranges.get(n)||[];r.geometry.groups.forEach((n,r)=>{n.materialIndex=e&&t[r]?.sectioned?1:0})}}let o=W?.pick.get(n);o&&(o.visible=i&&e&&!t)}if(W){W.root.visible=e&&!t;for(let e of W.meshes)e.mesh.visible=!B.has(e.bucket.pid)}for(let[e,t]of Object.entries(Je))t.visible=!!Xe[e];if(U&&(U.visible=!t),Qe&&(Qe.visible=!t),St&&(St.visible=!t),X?.rigid)for(let e of[`rbe2`,`rbe3`])X.rigid[e]&&(X.rigid[e].visible=!!Xe[e]&&!t);Ze&&(Ze.visible=$e.visible&&!t,R.uClassMask.value.set(...$e.classes.map(e=>+!!e)),R.uDepthBias.value=e?.004:.0015),Z&&En(e,t),N()}function Jt(e){let t=e+1,n=Math.min(t,4096),r=Math.ceil(t/n),i=new Uint8Array(n*r);i.fill(255,0,t);let a=new Te(i,n,r,oe,Ae);return a.needsUpdate=!0,J=i,{tex:a,w:n}}function Yt(e){U=new M;let t=(e,t)=>{if(!t.length)return;let n=new O(Ft(t),Q(new y({color:f[e]}),R));n.renderOrder=2,Je[e]=n,U.add(n)},n=(e,t)=>{if(!t.length)return;let n=new ie(Ft(t),Q(new pe({color:f[e],size:rt[e],sizeAttenuation:!1}),R));n.renderOrder=3,Je[e]=n,U.add(n)};t(`rbe2`,e.rigid.rbe2),t(`rbe3`,e.rigid.rbe3),n(`conm2`,e.masses),n(`spc`,e.spcs),S.add(U)}function Xt(){let e=I.positions.length/3,t=new Float32Array(e),n=L?.check?.cls;if(n)for(let r=0;r<e;r+=1)t[r]=n[r];let r=new k;r.setAttribute(`position`,Ue),r.setAttribute(`lbGroup`,We),r.setAttribute(`lbClass`,new D(t,1));let i=Q(new pe({color:16777215,size:it,sizeAttenuation:!1}),R,{node:!0});Ze=new ie(r,i),Ze.renderOrder=4,Ze.visible=!1,S.add(Ze)}function Zt(){let e=new me,t=new Map,n=I.positions,r=L?.groups?.nodeGroup,i=Q(new re({vertexColors:!0,side:2,toneMapped:!1,polygonOffset:!0,polygonOffsetFactor:1,polygonOffsetUnits:1}),R),a=Q(new y({vertexColors:!0,toneMapped:!1}),R),o=new y({visible:!1}),s=(e,t,i,a=0)=>{let o=e.length,s=new Float32Array(o*3),c=new Uint8Array(o*3),l=new Float32Array(o);for(let u=0;u<o;u+=1){let o=e[u],d=u*3;s[d]=n[o*3],s[d+1]=n[o*3+1],s[d+2]=n[o*3+2],l[u]=r?r[o]:0;let f=a+t[u/i|0]+1;c[d]=f&255,c[d+1]=f>>8&255,c[d+2]=f>>16&255}let u=new k;return u.setAttribute(`position`,new D(s,3).onUpload(ht)),u.setAttribute(`color`,new D(c,3,!0).onUpload(ht)),u.setAttribute(`lbGroup`,new D(l,1).onUpload(ht)),u.computeBoundingSphere(),u},c=(e,t)=>{t.frustumCulled=!1,e.add(t)};for(let n of I.groups){let r=new M;if(n.shell.length&&c(r,new ue(s(n.shell,n.shellElem,3),i)),n.beams.length){let e=s(n.beams,n.beamElem,2);(n.beamRanges||[{start:0,count:n.beams.length}]).forEach(t=>e.addGroup(t.start,t.count,0));let t=new O(e,[a,o]);r.userData.lines=t,c(r,t)}t.set(n.pid,r),e.add(r)}let l={},u=L?.rigids;if(u&&L.blocks.rigid_lines?.length){let t=L.blocks.rigid_lines;for(let[n,r]of[[`rbe2`,0],[`rbe3`,1]]){let i=[];for(let e=0;e<u.ofLine.length;e+=1)L.blocks.rigid_kinds[e]===r&&i.push(e);if(!i.length)continue;let o=new Uint32Array(i.length*2),d=new Int32Array(i.length);i.forEach((e,n)=>{o[n*2]=t[e*3+1],o[n*2+1]=t[e*3+2],d[n]=u.ofLine[e]});let f=new O(s(o,d,2,I.total),a);c(e,f),l[n]=f}}if(X={scene:e,groups:t,rigid:l,target:new je(K,K,{minFilter:se,magFilter:se,depthBuffer:!0})},W)for(let[e,n]of W.pick)t.get(e)?.add(n);$()}function Qt(e,t,n,r,i=X.scene,a=X.target){let o=b.outputColorSpace,s=b.getClearColor(new ye),c=b.getClearAlpha(),l=new Uint8Array(100);try{T.updateMatrixWorld(),T.setViewOffset(n,r,e-2,t-2,K,K),b.outputColorSpace=ee,b.setClearColor(0,0),b.setRenderTarget(a),b.clippingPlanes=A,b.clear(),b.render(i,T),b.readRenderTargetPixels(a,0,0,K,K,l)}finally{b.setRenderTarget(null),b.outputColorSpace=o,b.setClearColor(s,c),T.clearViewOffset()}return l}function $t(){if(!X||b.getContext().isContextLost())return;let e=[...X.groups.values(),...Object.values(X.rigid)],t=e.map(e=>e.visible);for(let t of e)t.visible=!0;let n=A;A=mt;try{let{w:e,h:t}=wt();Qt(0,0,e,t)}finally{A=n,e.forEach((e,n)=>{e.visible=t[n]})}}function en(){Mt();let e=()=>{At=null,I&&!X&&(Zt(),$t())};At=jt?window.requestIdleCallback(e,{timeout:2e3}):setTimeout(e,200)}let tn=new ce;function nn(e,t,n,r){if(!Ze?.visible||!I)return null;T.updateMatrixWorld(),tn.multiplyMatrices(T.projectionMatrix,T.matrixWorldInverse);let i=tn.elements,a=I.positions,o=L?.groups?.nodeGroup,s=L?.check?.cls,c=J?J.length:0,l=null,u=1/0,d=1/0,f=a.length/3;for(let p=0;p<f;p+=1){if(s&&!$e.classes[s[p]])continue;if(J&&o){let e=o[p]<0?L.groups.count:o[p];if(e<c&&J[e]===0)continue}let f=a[p*3],m=a[p*3+1],h=a[p*3+2];if(A.length&&j.normal.x*f+j.normal.y*m+j.normal.z*h+j.constant<0)continue;let g=i[3]*f+i[7]*m+i[11]*h+i[15];if(g<=0)continue;let _=((i[0]*f+i[4]*m+i[8]*h+i[12])/g*.5+.5)*n,v=(1-((i[1]*f+i[5]*m+i[9]*h+i[13])/g*.5+.5))*r,ee=(_-e)**2+(v-t)**2;if(ee>49)continue;let te=(i[2]*f+i[6]*m+i[10]*h+i[14])/g;(ee<u-1||Math.abs(ee-u)<=1&&te<d)&&(l=p,u=ee,d=te)}return l}async function rn(e){let t=++_t,n=L?.plan,r=new M;r.visible=!1;let i=new Map,a=[],o=n?.beams||0,s={positions:I.positions,beams:L.blocks.beams,orient:L.orient||null,offsets:L.offsets||null},c=L.groups?.elemGroup,l=0,u=0;e?.(0);for(let d of n?.buckets||[]){let n=d.rows.length,f=Ot(d.profile),p=new Float32Array(n);for(let e=0;e<n;e+=1)p[e]=c?c[d.elems[e]]:0;f.setAttribute(`lbGroup`,new Fe(p,1));let m=Q(new ae({color:h(d.pid),side:2,...ot}),R,{colorable:!0}),g=new Pe(f,m,n);g.frustumCulled=!1;let _=g.instanceMatrix.array;for(let i=0;i<n;i+=dt){let a=Math.min(n,i+dt);if(u+=et(s,d.rows,_,i,a),l+=a-i,o>dt&&(e?.(l/o),await bt(),t!==_t))return f.dispose(),m.dispose(),q(r),null}g.instanceMatrix.needsUpdate=!0,r.add(g);let v=new Float32Array(n*3);for(let e=0;e<n;e+=1){let t=d.elems[e]+1;v[e*3]=(t&255)/255,v[e*3+1]=(t>>8&255)/255,v[e*3+2]=(t>>16&255)/255}let ee=Q(new re({toneMapped:!1,side:2}),R),te=new Pe(f,ee,n);te.instanceMatrix=g.instanceMatrix,te.instanceColor=new Fe(v,3),te.frustumCulled=!1;let ne=i.get(d.pid);ne||(ne=new M,i.set(d.pid,ne)),ne.add(te),a.push({mesh:g,bucket:d,mat:m})}if(t!==_t)return q(r),null;if(S.add(r),W={root:r,meshes:a,pick:i,ready:!0,fallbacks:u},X)for(let[e,t]of i)X.groups.get(e)?.add(t);return e?.(1),W}let an=e=>{let t=I.positions;return[t[e*3],t[e*3+1],t[e*3+2]]},on=new Set;function sn(e,t,n,r,i){let a=new ze;a.setPositions(e);let o=new Be({color:t,linewidth:n,transparent:!0,opacity:r,depthTest:!1,worldUnits:!1}),{w:s,h:c}=wt();o.resolution.set(s,c),on.add(o),o.addEventListener(`dispose`,()=>on.delete(o));let l=new Ye(a,o);return l.renderOrder=i,l}function cn(e,t,n){let r=new k;return r.setAttribute(`position`,new he(e,3)),new O(r,new y({color:t,depthTest:n}))}function ln(e,t,n,r,i=1){return un(e.flatMap(an),t,n,r,i)}function un(e,t,n,r,i=1,a=vt()){let o=new k;o.setAttribute(`position`,new he(e,3));let s=new pe({color:t,size:n,sizeAttenuation:!1,depthTest:r,map:a,alphaTest:.5,transparent:i<1,opacity:i});return s.userData.sharedMap=!0,new ie(o,s)}let dn=e=>e==null?null:typeof e==`number`?{kind:`element`,index:e}:e;function fn(n){if(!I||!L)return null;if(n.kind===`element`){if(n.index<0||n.index>=I.total)return null;let e=t(L,I,n.index);return{nodes:e,segs:e.length===2?[...an(e[0]),...an(e[1])]:e.flatMap((t,n)=>[...an(t),...an(e[(n+1)%e.length])]),beam:e.length===2}}if(n.kind===`node`)return{nodes:[n.index],segs:[],beam:!1};let r=Z?.spec?.ghost;if(n.kind===`ghost`&&r&&n.index<r.items.length){let e=r.items[n.index],t=e=>[r.positions[e*3],r.positions[e*3+1],r.positions[e*3+2]],i=e.nodes,a;return a=e.type===`rigid`?i.slice(1).flatMap(e=>[...t(i[0]),...t(e)]):i.length===2?[...t(i[0]),...t(i[1])]:i.flatMap((e,n)=>[...t(e),...t(i[(n+1)%i.length])]),{nodes:[],segs:a,beam:i.length===2,points:e.type===`rigid`?t(i[0]):null}}if(n.kind===`ghost-node`&&r&&n.index<r.nodes.length){let e=r.nodes[n.index];return{nodes:[],segs:[],beam:!1,points:[r.positions[e*3],r.positions[e*3+1],r.positions[e*3+2]]}}if(n.kind===`rbe`&&L.rigids&&n.index<L.rigids.count){let t=e(L,L.rigids,n.index);return{nodes:t,segs:t.slice(1).flatMap(e=>[...an(t[0]),...an(e)]),beam:!1}}return null}function pn(e){let n=[];for(let r=0;r<I.total;r+=1)t(L,I,r).includes(e)&&n.push(r);return n}function mn(e){let t=I.elemRow[e],n=I.elemKind[e],r=L.blocks;return n===0?r.beams[t*4+1]:n===1?r.tris[t*5+1]:r.quads[t*6+1]}function hn(e,n){let r=t(L,I,e);if(r.length===2){if(Gt()){let t=W.meshes.find(t=>t.bucket.elems.includes(e));if(t){let r=t.bucket.elems.indexOf(e),i=new ue(t.mesh.geometry.clone(),new ae({color:t.mat.color,side:2,...ot}));i.geometry.deleteAttribute(`lbGroup`),i.matrixAutoUpdate=!1,i.matrix.fromArray(t.mesh.instanceMatrix.array,r*16),n.add(i);return}}n.add(cn([...an(r[0]),...an(r[1])],h(mn(e)),!0));return}let i=r.length===3?[r]:[[r[0],r[1],r[2]],[r[0],r[2],r[3]]],a=new k;a.setAttribute(`position`,new he(i.flat().flatMap(an),3)),n.add(new ue(a,new ae({color:h(mn(e)),side:2,...ot,polygonOffset:!0,polygonOffsetFactor:1,polygonOffsetUnits:1})))}function gn(e,t,n){e.transparent!==t&&(e.transparent=t,e.needsUpdate=!0),e.opacity=t?n:1,e.depthWrite=!t}function _n(e){for(let t of Ke.values()){for(let n of t.shellMats)gn(n,e,.16);for(let n of t.beamMats)gn(n,e,.34);t.edgeMat&&(t.edgeMat.opacity=e?.14:.55,t.edgeMat.depthWrite=!e)}for(let t of W?.meshes||[])gn(t.mat,e,.14)}function vn(e,t,n,r,i){let a=t.length/2,o=new Float32Array(a*6),s=new Float32Array(a*2);for(let n=0;n<a;n+=1){for(let r=0;r<2;r+=1){let i=t[n*2+r];o[n*6+r*3]=e[i*3],o[n*6+r*3+1]=e[i*3+1],o[n*6+r*3+2]=e[i*3+2]}s[n*2+1]=8}let c=new k;c.setAttribute(`position`,new D(o,3)),c.setAttribute(`lineDistance`,new D(s,1));let l=new O(c,new le({color:n,dashSize:1,gapSize:1,transparent:r<1,opacity:r,depthWrite:!1}));return l.renderOrder=i,l}function yn(e,t){let n=new Float32Array(t.length*3);for(let r=0;r<t.length;r+=1){let i=t[r];n[r*3]=e[i*3],n[r*3+1]=e[i*3+1],n[r*3+2]=e[i*3+2]}return n}function bn(e,t,n,r,{opacity:i=1,dashed:a=!1}={}){let o=new ze;o.setPositions(e);let s=new Be({color:t,linewidth:n,transparent:i<1,opacity:i,worldUnits:!1}),{w:c,h:l}=wt();s.resolution.set(c,l),on.add(s),s.addEventListener(`dispose`,()=>on.delete(s));let u=new Ye(o,s);if(a){u.computeLineDistances();let t=0,n=e.length/6;for(let r=0;r<n;r+=1)t+=Math.hypot(e[r*6+3]-e[r*6],e[r*6+4]-e[r*6+1],e[r*6+5]-e[r*6+2]);let r=Math.max(t/Math.max(n,1)/8,1e-9);s.dashed=!0,s.dashSize=r,s.gapSize=r}return u.renderOrder=r,u}function xn(e,t,n,r,i){let a=t.length,o=new Float32Array(a*3),s=new Uint8Array(a*3);for(let c=0;c<a;c+=1){let a=t[c];o[c*3]=e[a*3],o[c*3+1]=e[a*3+1],o[c*3+2]=e[a*3+2];let l=i+n[c/r|0]+1;s[c*3]=l&255,s[c*3+1]=l>>8&255,s[c*3+2]=l>>16&255}let c=new k;return c.setAttribute(`position`,new D(o,3)),c.setAttribute(`color`,new D(s,3,!0)),c.computeBoundingSphere(),c}function Sn(){Z?.focus&&(S.remove(Z.focus),q(Z.focus),Z.focus=null)}function Cn(){Z?.section&&(S.remove(Z.section),q(Z.section),Z.section=null)}function wn(){Z&&=(Sn(),Cn(),S.remove(Z.root),q(Z.root),q(Z.pick),Z.target.dispose(),null)}function Tn(){if(Cn(),!Z||!W?.ready)return;let e=Z.spec.elemClass;if(!e)return;let t=new M,n=L?.groups?.elemGroup,r=Q(new ae({color:16777215,side:2,...ot}),R),i=new ye;for(let a of W.meshes){let o=a.bucket.elems;for(let s of[1,2]){let c=[];for(let t=0;t<o.length;t+=1)e[o[t]]===s&&c.push(t);if(!c.length)continue;let l=a.mesh.geometry,u=new k;u.setAttribute(`position`,l.getAttribute(`position`)),u.setIndex(l.getIndex());let d=new Float32Array(c.length);c.forEach((e,t)=>{d[t]=n?n[o[e]]:0}),u.setAttribute(`lbGroup`,new Fe(d,1));let f=new Pe(u,r,c.length);f.frustumCulled=!1;let p=a.mesh.instanceMatrix.array,m=f.instanceMatrix.array;i.set(s===1?g.added:g.changed),c.forEach((e,t)=>{for(let n=0;n<16;n+=1)m[t*16+n]=p[e*16+n];f.setColorAt(t,i)}),f.instanceMatrix.needsUpdate=!0,f.userData.layer=s===1?`added`:`changed`,t.add(f)}}Z.section=t,S.add(t)}function En(e,t){let n=Z.layers,r=n.unchanged&&!n.onlyChanged;if(z&&(z.visible=!t&&r),W&&(W.root.visible=e&&!t&&r),U&&(U.visible=!1),X?.rigid)for(let e of[`rbe2`,`rbe3`])X.rigid[e]&&(X.rigid[e].visible=!1);for(let[e,r]of Object.entries(Z.layer))for(let i of r)i.visible=!!n[e]&&!t;for(let e of Z.pick.children)e.visible=!!n[e.userData.layer];if(Z.section){Z.section.visible=e&&!t;for(let e of Z.section.children)e.visible=!!n[e.userData.layer]}Z.focus&&(Z.focus.visible=!t)}function Dn(e){let t=new M,n=new me,r={added:[],changed:[],removed:[],moved:[],spc:[]},i=I.positions,a=I.total,o=L?.rigids?.count||0,s=new re({vertexColors:!0,side:2,toneMapped:!1}),c=new y({vertexColors:!0,toneMapped:!1}),l=(e,t)=>{e.userData.layer=t,e.frustumCulled=!1,n.add(e)},u=(e,n)=>{r[e].push(n),t.add(n)};for(let[t,n]of[[1,`added`],[2,`changed`]]){let r=g[n],o=e.buffers?.[t];if(o?.shell.length&&(u(n,new ue(Ft(o.shell),Q(new ae({color:r,side:2,...ot,polygonOffset:!0,polygonOffsetFactor:1,polygonOffsetUnits:1}),R))),l(new ue(xn(i,o.shell,o.shellElem,3,0),s),n)),o?.edges.length){let e=new O(Ft(o.edges),Q(new y({color:new ye(r).multiplyScalar(.45)}),R));e.renderOrder=1,u(n,e)}o?.beams.length&&(u(n,bn(yn(i,o.beams),r,3,3)),l(new O(xn(i,o.beams,o.beamElem,2,0),c),n));let d=e.rigid?.[t];d?.segs.length&&(u(n,bn(yn(i,d.segs),r,2,3)),l(new O(xn(i,d.segs,d.item,2,a),c),n))}let d=(e,t,n,r)=>{if(!t?.length)return;let i=Q(new pe({color:n,size:9,sizeAttenuation:!1,depthTest:!1,map:r,alphaTest:r?.5:0}),R);r&&(i.userData.sharedMap=!0);let a=new ie(Ft(Uint32Array.from(t)),i);a.renderOrder=7,u(e,a)};d(`added`,e.nodes?.added,g.added,vt()),d(`moved`,e.nodes?.moved,g.changed,vt()),d(`spc`,e.nodes?.spc,g.changed,null);let f=e.ghost;if(f&&f.positions.length){let e=f.positions,t=a+o,n=g.removed;if(f.shell.length){let r=new k;r.setAttribute(`position`,new D(e,3)),r.setIndex(new D(f.shell,1));let i=new ue(r,new re({color:n,transparent:!0,opacity:.26,depthWrite:!1,side:2}));i.renderOrder=4,u(`removed`,i),l(new ue(xn(e,f.shell,f.shellItem,3,t),s),`removed`)}if(f.edges.length&&u(`removed`,vn(e,f.edges,n,.95,5)),f.beams.length&&(u(`removed`,bn(yn(e,f.beams),n,2,5,{dashed:!0})),l(new O(xn(e,f.beams,f.beamItem,2,t),c),`removed`)),f.rigid.length&&(u(`removed`,bn(yn(e,f.rigid),n,2,5,{dashed:!0})),l(new O(xn(e,f.rigid,f.rigidItem,2,t),c),`removed`)),f.nodes.length){let t=new Float32Array(f.nodes.length*3);f.nodes.forEach((n,r)=>{t[r*3]=e[n*3],t[r*3+1]=e[n*3+1],t[r*3+2]=e[n*3+2]});let r=un(t,n,11,!1,1,yt());r.material.userData.sharedMap=!0,r.renderOrder=7,u(`removed`,r)}}return S.add(t),{spec:e,layers:{added:!0,changed:!0,removed:!0,moved:!0,spc:!0,unchanged:!0,onlyChanged:!1},root:t,layer:r,pick:n,target:new je(K,K,{minFilter:se,magFilter:se,depthBuffer:!0}),section:null,focus:null}}function On(e,t,n,r){T.updateMatrixWorld(),tn.multiplyMatrices(T.projectionMatrix,T.matrixWorldInverse);let i=tn.elements,a=null,o=1/0,s=(s,c,l)=>{for(let u=0;u<c.length;u+=1){let d=c[u],f=s[d*3],p=s[d*3+1],m=s[d*3+2];if(A.length&&j.normal.x*f+j.normal.y*p+j.normal.z*m+j.constant<0)continue;let h=i[3]*f+i[7]*p+i[11]*m+i[15];if(h<=0)continue;let g=((i[0]*f+i[4]*p+i[8]*m+i[12])/h*.5+.5)*n,_=(1-((i[1]*f+i[5]*p+i[9]*m+i[13])/h*.5+.5))*r,v=(g-e)**2+(_-t)**2;v<=49&&v<o&&(o=v,a=l(d,u))}},c=Z.layers,l=Z.spec.nodes||{};for(let e of[`added`,`moved`,`spc`])c[e]&&l[e]?.length&&s(I.positions,l[e],e=>({kind:`node`,index:e}));let u=Z.spec.ghost;return c.removed&&u?.nodes.length&&s(u.positions,u.nodes,(e,t)=>({kind:`ghost-node`,index:t})),a}function kn(e,t,n,r,i,a,o){let c=On(e-n.left,t-n.top,a,o);if(c)return c;let l=Qt(r,i,a,o,Z.pick,Z.target),u=I.total,d=L?.rigids?.count||0,f=u+d+(Z.spec.ghost?.items.length||0),p=null,m=1/0;for(let e=0;e<K;e+=1)for(let t=0;t<K;t+=1){let n=(e*K+t)*4,r=s(l[n],l[n+1],l[n+2]);if(r===null||r>=f)continue;let i=(t-2)**2+(e-2)**2;i<m&&(m=i,p=r)}return p==null?Z.layers.onlyChanged||!Z.layers.unchanged?null:void 0:p<u?{kind:`element`,index:p}:p<u+d?{kind:`rbe`,index:p-u}:{kind:`ghost`,index:p-u-d}}function An(){if(!l.clientWidth||!l.clientHeight)return;let{w:e,h:t}=wt(),n=e/t,r=Math.max(Math.min((C.right-C.left)/2,(C.top-C.bottom)/2),1e-9),i=(C.right+C.left)/2,a=(C.top+C.bottom)/2,o=n>=1?r*n:r,s=n>=1?r:r/n;C.left=i-o,C.right=i+o,C.top=a+s,C.bottom=a-s,C.updateProjectionMatrix(),w.aspect=n,w.updateProjectionMatrix();for(let n of on)n.resolution.set(e,t);b.setPixelRatio(gt()),b.setSize(e,t,!1),N()}let jn=typeof ResizeObserver<`u`?new ResizeObserver(An):null;jn?.observe(l);let Mn=null;function Nn(){Mn?.removeEventListener?.(`change`,Pn),Mn=typeof window.matchMedia==`function`?window.matchMedia(`(resolution: ${window.devicePixelRatio||1}dppx)`):null,Mn?.addEventListener?.(`change`,Pn)}function Pn(){Nn(),b.setPixelRatio(gt()),An()}return Nn(),N(),{setModel(e,{edges:t=!0,extras:n=null}={}){Vt(),I=e,L=n,V=t,Ue=new D(e.positions,3);let i=e.positions.length/3,a=new Float32Array(i),o=n?.groups?.nodeGroup;if(o)for(let e=0;e<i;e+=1)a[e]=o[e];We=new D(a,1);let s=n?.groups?.count||0,{tex:l,w:u}=Jt(s);Ge=l,R={uGroupVis:{value:l},uGroupVisW:{value:u},uNoGroup:{value:s},uColorByGroup:{value:0},uGroupPalette:{value:c.map(e=>new ye(e))},uNoGroupColor:{value:new ye(p)},uClassMask:{value:new E(1,1,1)},uClassColors:{value:d.map(e=>new ye(e))},uDepthBias:{value:.0015}},z=new M;let f=new y({visible:!1});for(let t of e.groups){let e=new M,n={root:e,shell:null,edges:null,beams:null,beamMats:[],shellMats:[],beamCards:[],shellCards:[],edgeMat:null};if(t.shell.length){let r=Ft(t.shell);(t.shellRanges?.length?t.shellRanges:[{card:``,start:0,count:t.shell.length}]).forEach((e,i)=>{r.addGroup(e.start,e.count,i),n.shellMats.push(Q(new ae({color:t.color,side:2,...ot,polygonOffset:!0,polygonOffsetFactor:1,polygonOffsetUnits:1}),R,{colorable:!0})),n.shellCards.push(e.card)}),n.shell=new ue(r,n.shellMats),e.add(n.shell)}if(t.edges.length&&(n.edgeMat=Q(new y({color:new ye(t.color).multiplyScalar(.45),transparent:!0,opacity:.55}),R),n.edges=new O(Ft(t.edges),n.edgeMat),n.edges.renderOrder=1,e.add(n.edges)),t.beams.length){let r=Ft(t.beams);(t.beamRanges?.length?t.beamRanges:[{card:``,start:0,count:t.beams.length}]).forEach((e,i)=>{r.addGroup(e.start,e.count,i),n.beamMats.push(Q(new y({color:t.color}),R,{colorable:!0})),n.beamCards.push(e.card)}),n.beams=new O(r,[...n.beamMats,f]),e.add(n.beams)}Ke.set(t.pid,n),z.add(e)}S.add(z),Yt(e),Xt(),qt(),$(),Ht(r.iso.dir,r.iso.up),en()},setGroupVisible(e,t){t?B.delete(e):B.add(e),$()},setGroupsVisible(e){if(!J||!Ge)return;let t=Math.min(e.length,J.length-1);for(let n=0;n<t;n+=1)J[n]=e[n]?255:0;Ge.needsUpdate=!0,N()},setEdges(e){V=!!e,$()},setMarkers(e){Xe={...Xe,...e},$()},setNodes(e){$e={...$e,...e},$()},setNodeSet(e,{color:t=f.spc}={}){zt(),I&&e?.length&&(Qe=new ie(Ft(Uint32Array.from(e)),Q(new pe({color:t,size:at,sizeAttenuation:!1,depthTest:!1}),R)),Qe.renderOrder=6,S.add(Qe)),$()},setColorMode(e){H=e,qt()},async setRenderMode(e,{onProgress:t}={}){if(!I)return{fallbacks:0};if(qe=e===`section`?`section`:`line`,qe===`section`&&!W){if(!await rn(t))return{fallbacks:0,cancelled:!0};Z&&(_n(!0),Tn()),qt()}return $(),{fallbacks:W?.fallbacks||0}},setClip(e){if(Ct=e&&e.axis?e:null,!Ct||!I)A=mt;else{let e={x:0,y:1,z:2}[Ct.axis],t=I.bounds||{min:[-I.radius,-I.radius,-I.radius],max:[I.radius,I.radius,I.radius]},n=t.min[e]+(t.max[e]-t.min[e])*Math.min(Math.max(Ct.position,0),1),r=[0,0,0];r[e]=Ct.flip?1:-1,j.normal.set(...r),j.constant=Ct.flip?-n:n,A=[j]}N()},setProjection(e){Wt(e===`persp`?w:C)},setView(e){let t=r[e]||r.iso;Y?.bounds?Ht(t.dir,t.up,Y.bounds.center,Y.bounds.radius):Ht(t.dir,t.up)},fit(){I&&(Y?.bounds?Ut(Y.bounds.center,Y.bounds.radius):Ut([0,0,0],I.radius))},frameNodes(e){if(!I)return;let t=n(I.positions,e,I.radius*.12);t&&Ut(t.center,t.radius*1.15)},pickAt(e,t){if(!I)return null;let n=x.getBoundingClientRect(),r=Math.max(Math.round(n.width),1),i=Math.max(Math.round(n.height),1),a=Math.floor(e-n.left),o=Math.floor(t-n.top);if(a<0||o<0||a>=r||o>=i||Y)return null;if(Z){let s=kn(e,t,n,a,o,r,i);if(s!==void 0)return N(),s}let c=nn(e-n.left,t-n.top,r,i);if(c!=null)return{kind:`node`,index:c};X||(Mt(),Zt());let l=Qt(a,o,r,i),u=null,d=1/0,f=I.total+(L?.rigids?.count||0);for(let e=0;e<K;e+=1)for(let t=0;t<K;t+=1){let n=(e*K+t)*4,r=s(l[n],l[n+1],l[n+2]);if(r===null||r>=f)continue;let i=(t-2)**2+(e-2)**2;i<d&&(d=i,u=r)}return N(),u==null?null:u<I.total?{kind:`element`,index:u}:{kind:`rbe`,index:u-I.total}},highlight(e){It();let t=dn(e);if(!t||!I){N();return}let n=fn(t);if(!n){N();return}let r=new M;if(n.segs.length&&(r.add(sn(n.segs,G.outline,G.elemOutlinePx,.5,10)),r.add(sn(n.segs,G.core,G.elemPx,.8,11))),t.kind!==`element`&&(n.points||n.nodes.length)){let e=n.points||(t.kind===`node`?n.nodes:n.nodes.slice(0,1)).flatMap(an),i=un(e,G.outline,G.nodeOutlinePx,!1,.5);i.renderOrder=12;let a=un(e,G.core,G.nodePx,!1,.8);a.renderOrder=13,r.add(i,a)}xt=r,S.add(r),N()},setIsolate(e){Lt();let r=dn(e);if(r&&I&&L){let e=fn(r);if(e){let i=new M,a=r.kind===`element`?[r.index]:r.kind===`node`?pn(r.index):[];for(let e of a)hn(e,i);if(r.kind===`rbe`){let t=L.rigids.kind[r.index]===0?`rbe2`:`rbe3`;i.add(cn(e.segs,f[t],!0))}let o=new Set(e.nodes);for(let e of a)for(let n of t(L,I,e))o.add(n);i.add(ln([...o],d[0],6,!0)),S.add(i),Y={obj:i,bounds:n(I.positions,[...o],I.radius*.04)}}}$()},getCameraState(){if(!I)return null;let{w:e,h:t}=wt(),n=e/t,r=T.position.distanceTo(P.target),i=T===C?Math.min((C.right-C.left)/2,(C.top-C.bottom)/2)/C.zoom:r*Math.tan(ct*Math.PI/360)*Math.min(1,n);return{projection:T===C?`ortho`:`persp`,position:T.position.toArray(),target:P.target.toArray(),quaternion:T.quaternion.toArray(),up:T.up.toArray(),view:i,radius:I.radius,center:[...I.center]}},setCameraState(e){if(I&&e?.position&&e?.target){He+=1;try{e.projection&&e.projection===`persp`!=(T===w)&&Wt(e.projection===`persp`?w:C);let t=I.radius,n=new E(...e.target),r=new E(...e.position);if(T===w&&e.projection===`ortho`&&e.view>0){let{w:t,h:i}=wt(),a=e.view/(Math.tan(ct*Math.PI/360)*Math.min(1,t/i));r.sub(n).normalize().multiplyScalar(a).add(n)}if(T.position.copy(r),P.target.copy(n),T===C){C.zoom=Le((C.right-C.left)/2,(C.top-C.bottom)/2,e.view);let n=r.length()+t*20;C.near=-n,C.far=n}else{let e=r.distanceTo(n);w.near=Math.max(e*.001,t*1e-5),w.far=r.length()+t*8}T.up.copy(st),T.updateProjectionMatrix(),P.update()}finally{--He}N()}},onCameraChange(e){return Ve.add(e),()=>Ve.delete(e)},setPidHighlight(e){Rt();let t=new Set((e||[]).map(Number)),n=0;if(I&&t.size){let e=new M;for(let r of I.groups)if(t.has(r.pid)){if(n+=1,r.beams.length){let t=r.beams.length/2;if(t<=ft){let n=new Float32Array(t*6),i=I.positions;for(let e=0;e<r.beams.length;e+=1){let t=r.beams[e];n[e*3]=i[t*3],n[e*3+1]=i[t*3+1],n[e*3+2]=i[t*3+2]}e.add(sn(n,G.outline,G.elemOutlinePx,.5,8)),e.add(sn(n,G.core,3,.95,9))}else{let t=new O(Ft(r.beams),Q(new y({color:G.core,depthTest:!1}),R));t.renderOrder=9,e.add(t)}}if(r.shell.length){let t=new ue(Ft(r.shell),Q(new re({color:G.core,transparent:!0,opacity:.35,depthTest:!1,depthWrite:!1,side:2}),R));t.renderOrder=8,e.add(t)}if(r.edges.length){let t=new O(Ft(r.edges),Q(new y({color:G.core,depthTest:!1,transparent:!0,opacity:.9}),R));t.renderOrder=9,e.add(t)}}e.children.length&&(St=e,S.add(e))}return $(),n},setDiff(e){let t=Z?.layers;wn(),I&&e?(Z=Dn(e),t&&(Z.layers=t),Gt()&&Tn(),_n(!0)):_n(!1),qt(),$()},setDiffLayers(e){Z&&(Z.layers={...Z.layers,...e},$())},setDiffFocus(e){if(Z){if(Sn(),e){let t=new M;if(e.segs?.length&&t.add(bn(Float32Array.from(e.segs),d[0],2,8,{opacity:.75,dashed:!0})),e.arrow){let{from:n,to:r}=e.arrow;t.add(bn(Float32Array.from([...n,...r]),g.changed,2,8,{opacity:.9,dashed:!0}))}if(e.points?.length){let n=un(e.points,d[0],12,!1,.7,yt());n.renderOrder=9,t.add(n)}Z.focus=t,S.add(t)}$()}},frameDiff(){if(!I||!Z)return!1;let e=Z.spec,t=[1/0,1/0,1/0],n=[-1/0,-1/0,-1/0],r=0,i=(e,i)=>{for(let r=0;r<3;r+=1){let a=e[i*3+r];a<t[r]&&(t[r]=a),a>n[r]&&(n[r]=a)}r+=1};for(let t of e.frameNodes||[])i(I.positions,t);let a=e.ghost?.positions;if(a)for(let e=0;e<a.length/3;e+=1)i(a,e);return r?(Ut([0,1,2].map(e=>(t[e]+n[e])/2),Math.max(Math.hypot(n[0]-t[0],n[1]-t[1],n[2]-t[2])/2,I.radius*.12)*1.15),!0):!1},dispose(){Ve.clear(),cancelAnimationFrame(ke),ke=0,jn?.disconnect(),Mn?.removeEventListener?.(`change`,Pn),Mn=null,P.removeEventListener(`change`,N),P.removeEventListener(`change`,F),P.dispose(),Vt(),q(S),q(De.scene),x.removeEventListener(`webglcontextlost`,Nt),x.removeEventListener(`webglcontextrestored`,Pt),b.dispose(),b.forceContextLoss?.(),x.remove()}}}export{At as createViewerEngine};